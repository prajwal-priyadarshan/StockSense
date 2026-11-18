"""API gateway v0 entrypoint (PHASE-02 §6.8): `/v1/dashboard`, `/v1/stocks/{symbol}`,
`/v1/watchlist`, `/v1/system/status`, plus `/healthz`, `/readyz`, `/metrics`.

Every request acts for the tenant in its verified access token (`auth.require_auth` sets
`request.state.ctx`); no handler runs without one. The single-password login mints a token for the
owner workspace until registration exists (REMAINING-WORK A-34).
"""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Protocol

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from stocksense_clock import IST, Clock, LiveClock
from stocksense_config import Settings
from stocksense_data_access import (
    AlertsRepository,
    AnalysisReportsRepository,
    BarsRepository,
    BeliefHotCopy,
    BeliefRepository,
    ConversationsRepository,
    ForecastsRepository,
    LiveStateStore,
    ObjectStoreClient,
    PostgresPool,
    RedisClient,
    TradingRepository,
    WatchlistRepository,
)
from stocksense_llm_client import LLMGateway, OpenAICompatibleProvider
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    get_logger,
    render_latest,
    run_checks,
)
from stocksense_quotas import QuotaService
from stocksense_security import KeyRing
from stocksense_tenancy import TenantContext
from stocksense_tenant import TenantService
from stocksense_workflows.client import start_deep_analysis, start_eod_refresh
from stocksense_workflows.trading import TradeProposalWorkflow
from stocksense_workflows.trading_activities import cancel_open_orders
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from stocksense_gateway.auth import enforce_rate_limit, require_auth
from stocksense_gateway.hardening import install_hardening
from stocksense_gateway.routers import (
    accounts,
    alerts,
    analysis,
    calibration,
    chat,
    dashboard,
    screener,
    stocks,
    system,
    trading,
    watchlist,
)
from stocksense_gateway.routers import auth as auth_router

SERVICE_NAME = "gateway"


def _log_store_reset(message: str) -> None:
    """A wiped counter store means limits were not enforced for a while: say so visibly."""
    get_logger(__name__).error("quota_store_reset", extra={"detail": message})


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock: Clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self.bars_repo = BarsRepository(self.postgres)
        self.forecasts_repo = ForecastsRepository(self.postgres)
        self.beliefs_repo = BeliefRepository(self.postgres)
        self.conversations_repo = ConversationsRepository(self.postgres)
        self.alerts_repo = AlertsRepository(self.postgres)
        self.trading_repo = TradingRepository(self.postgres)
        self.operator = (
            "operator"  # the single user in v1; a real identity lands with multi-tenancy
        )
        self.analysis_repo = AnalysisReportsRepository(self.postgres)
        self._temporal: Client | None = None
        self.llm = _build_llm(self.settings, self.clock)
        self.watchlist_repo = WatchlistRepository(self.postgres)
        self.live_state = LiveStateStore(self.redis)
        self.quota = QuotaService(self.redis, self.clock.now, on_store_reset=_log_store_reset)
        self.belief_hot_copy = BeliefHotCopy(self.redis)
        # The single-password login (REMAINING-WORK A-34) authenticates as this owner workspace.
        # It is used only to mint the token; every request then acts for the tenant in its token.
        self.owner_ctx = self.settings.owner_context()
        # Accounts (A-34): its own pool, as the `stocksense_tenantsvc` login, and only when the
        # password and master key are configured.
        self.objects = ObjectStoreClient(
            self.settings.s3_endpoint_url,
            self.settings.s3_access_key,
            self.settings.s3_secret_key.get_secret_value() if self.settings.s3_secret_key else None,
            self.settings.s3_bucket,
        )
        self.tenant_pool: PostgresPool | None = None
        self.tenant_service: TenantService | None = None
        dsn = self.settings.tenant_service_dsn
        if dsn is not None and self.settings.platform_master_key is not None:
            self.tenant_pool = PostgresPool(dsn)
            self.tenant_service = TenantService.from_secrets(
                self.tenant_pool,
                master_key_b64=self.settings.platform_master_key.get_secret_value(),
                signing_secret=self.settings.gateway_jwt_secret.get_secret_value(),
                retired_signing_secrets=tuple(
                    s.get_secret_value() for s in self.settings.gateway_jwt_retired_secrets
                ),
                clock=self.clock,
                objects=self.objects,
            )

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.postgres.open()
        try:  # exports are stored here; a missing bucket is created, an unreachable store is not fatal
            await self.objects.ensure_bucket()
        except Exception:  # noqa: BLE001
            get_logger(__name__).warning("object_store_unavailable", exc_info=True)
        if self.tenant_pool is not None:
            await self.tenant_pool.open()

    async def stop(self) -> None:
        await self.redis.close()
        if self.tenant_pool is not None:
            await self.tenant_pool.close()
        await self.postgres.close()

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"postgres": self.postgres.ping, "redis": self.redis.ping}

    async def _temporal_client(self) -> Client:
        if self._temporal is None:
            self._temporal = await Client.connect(
                self.settings.temporal_address, namespace=self.settings.temporal_namespace
            )
        return self._temporal

    async def start_analysis(
        self, ctx: TenantContext, symbol: str, horizon: int, snapshot: date
    ) -> str:
        handle = await start_deep_analysis(
            await self._temporal_client(),
            tenant_id=str(ctx.tenant_id),
            symbol=symbol,
            horizon=horizon,
            snapshot=snapshot,
        )
        return str(handle.id)

    async def analysis_status(self, workflow_id: str) -> str | None:
        """The Temporal status of a run, or None when no run has that id."""
        try:
            description = (
                await (await self._temporal_client()).get_workflow_handle(workflow_id).describe()
            )
        except RPCError as exc:
            if exc.status == RPCStatusCode.NOT_FOUND:
                return None
            raise
        return description.status.name.lower() if description.status else None

    async def refresh_stale_belief(self) -> str:
        """Chat's fast-refresh hook (PHASE-06 §16 2026-10-13): start, or join, today's
        `EodWorkflow` and return its workflow id without waiting for it to finish. Safe to call
        on every stale-belief question - idempotent, and never blocks the chat response on a
        full day's recompute."""
        as_of = self.clock.now().astimezone(IST).date()
        handle = await start_eod_refresh(await self._temporal_client(), as_of)
        return str(handle.id)

    async def analysis_progress(self, workflow_id: str) -> list[str] | None:
        """The stages `DeepAnalysisWorkflow` has reached so far (PHASE-06 §16 2026-10-13: SSE
        progress), via its `progress` query. None when no run has that id."""
        try:
            handle = (await self._temporal_client()).get_workflow_handle(workflow_id)
            stages = await handle.query("progress")
        except RPCError as exc:
            if exc.status == RPCStatusCode.NOT_FOUND:
                return None
            raise
        return list(stages)

    async def signal_proposal(self, proposal_id: str, decision: str, by: str) -> None:
        """Send an approve or reject signal to the proposal's approval workflow."""
        handle = (await self._temporal_client()).get_workflow_handle(f"trade-{proposal_id}")
        if decision == "approve":
            await handle.signal(TradeProposalWorkflow.approve, by)
        else:
            await handle.signal(TradeProposalWorkflow.reject, by)

    def reauthenticate(self, password: str) -> bool:
        """A fresh password check for sensitive actions. Constant-time, so it leaks no timing."""
        expected = self.settings.gateway_login_password.get_secret_value()
        return hmac.compare_digest(password.encode(), expected.encode())

    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str
    ) -> list[str]:
        """Set the kill switch. Activating it cancels open orders in the same request."""
        now = self.clock.now()
        await self.trading_repo.set_killswitch(ctx, active=active, reason=reason, by=by, at=now)
        if not active:
            return []
        return await cancel_open_orders(self.postgres, ctx, now)

    async def known_symbols(self) -> set[str]:
        """Symbols the system has daily bars for. The Conductor only routes to these."""
        async with self.postgres.connection() as conn:
            rows = await conn.fetch("SELECT DISTINCT symbol FROM market.bars_1d")
        return {str(row["symbol"]) for row in rows}


class AppStateProtocol(Protocol):
    settings: Settings
    watchlist_repo: WatchlistRepository
    bars_repo: BarsRepository
    forecasts_repo: ForecastsRepository
    beliefs_repo: BeliefRepository
    conversations_repo: ConversationsRepository
    alerts_repo: AlertsRepository
    trading_repo: TradingRepository
    operator: str
    analysis_repo: AnalysisReportsRepository
    llm: LLMGateway | None
    live_state: LiveStateStore
    belief_hot_copy: BeliefHotCopy
    clock: Clock
    redis: RedisClient
    owner_ctx: TenantContext

    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def readiness_checks(self) -> dict[str, HealthCheck]: ...
    async def known_symbols(self) -> set[str]: ...
    async def signal_proposal(self, proposal_id: str, decision: str, by: str) -> None: ...
    def reauthenticate(self, password: str) -> bool: ...
    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str
    ) -> list[str]: ...
    async def start_analysis(
        self, ctx: TenantContext, symbol: str, horizon: int, snapshot: date
    ) -> str: ...
    async def analysis_status(self, workflow_id: str) -> str | None: ...
    async def analysis_progress(self, workflow_id: str) -> list[str] | None: ...
    async def refresh_stale_belief(self) -> str: ...


def _build_llm(settings: Settings, clock: Clock) -> LLMGateway | None:
    """The model gateway, or None when no endpoint is configured. Without a model the chat
    answers from the deterministic template, which is still accurate."""
    if not settings.llm_base_url or not settings.llm_model:
        return None
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    price = (settings.llm_price_input_per_million_usd, settings.llm_price_output_per_million_usd)
    provider = OpenAICompatibleProvider(settings.llm_base_url, key, price_per_million_tokens=price)
    return LLMGateway(
        provider,
        clock=clock,
        daily_budget_usd=settings.llm_daily_budget_usd or 0.0,
        price_per_million_tokens=price,
    )


def create_app(
    app_state: AppStateProtocol,
    *,
    jwt_secret: str = "dev-only-insecure-secret-change-me",
    retired_jwt_secrets: tuple[str, ...] = (),
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.app_state = app_state
        await app_state.start()
        try:
            yield
        finally:
            await app_state.stop()

    app = FastAPI(title="StockSense API Gateway", lifespan=lifespan)
    app.state.app_state = app_state  # also available before lifespan runs (e.g. in tests)

    # Dev dashboard (tools/dev-dashboard) is static HTML served from its own localhost port, so
    # browser fetches to the gateway are cross-origin - allow local dev origins (PHASE-02 §6.9).
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    install_hardening(app)

    app.include_router(auth_router.router, prefix="/v1")
    app.include_router(accounts.public, prefix="/v1")

    keys = KeyRing.from_secrets(jwt_secret, retired_jwt_secrets)
    app.state.jwt_keys = keys
    auth_dependency = Depends(require_auth(keys))
    limit_dependency = Depends(enforce_rate_limit)
    app.include_router(
        dashboard.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        stocks.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        calibration.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        screener.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(chat.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency])
    app.include_router(
        alerts.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        analysis.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        trading.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        watchlist.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        system.router, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )
    app.include_router(
        accounts.private, prefix="/v1", dependencies=[auth_dependency, limit_dependency]
    )

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> Response:
        status = await run_checks(await app_state.readiness_checks())
        return JSONResponse(
            {"healthy": status.healthy, "checks": status.checks},
            status_code=200 if status.healthy else 503,
        )

    @app.get("/metrics")
    async def metrics() -> Response:
        body, content_type = render_latest()
        return Response(content=body, media_type=content_type)

    return app


def main() -> None:
    import uvicorn

    settings = Settings()
    app = create_app(
        AppState(settings),
        jwt_secret=settings.gateway_jwt_secret.get_secret_value(),
        retired_jwt_secrets=tuple(
            s.get_secret_value() for s in settings.gateway_jwt_retired_secrets
        ),
    )
    uvicorn.run(app, host="0.0.0.0", port=8004)  # noqa: S104 - dev/container bind-all is intended


if __name__ == "__main__":
    main()
