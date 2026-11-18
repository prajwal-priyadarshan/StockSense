"""Sentinel entrypoint (G-13): consumes `belief.updated`, fires alerts on a crossing, writes the
alert and its state, pushes it over Redis for the WebSocket relay and publishes `alert.triggered`.

Rules are reloaded every 30 seconds, so a rule saved through the API takes effect within that
window without a restart. Tenants: the owner workspace today; the index already holds any number
(fan-out over every active tenant is REMAINING-WORK G-05 / A-27).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_alerts.sentinel import Rule, SubjectState
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import (
    AlertsRepository,
    PostgresPool,
    RedisClient,
    TradingRepository,
    WatchlistRepository,
)
from stocksense_events import DlqPublisher, EventConsumer, EventProducer, IdempotencyGuard
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    get_logger,
    render_latest,
    run_checks,
)
from stocksense_observability.metrics import counter
from stocksense_quotas import QuotaService
from stocksense_schemas import AlertTriggeredPayload, BeliefUpdatedPayload
from stocksense_schemas.envelope import EventEnvelope
from stocksense_tenancy import TenantContext

from stocksense_sentinel.engine import DeliveryLimiter, RuleIndex

logger = get_logger(__name__)

SERVICE_NAME = "sentinel"
RULE_REFRESH_SECONDS = 30.0
alerts_digested_total = counter(
    "sentinel_alerts_digested", "Alerts recorded but not pushed because the hourly cap was reached"
)
alerts_fired_total = counter("sentinel_alerts_fired", "Alerts fired by the Sentinel", ["severity"])


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self.alerts = AlertsRepository(self.postgres)
        self.watchlists = WatchlistRepository(self.postgres)
        self.trading = TradingRepository(self.postgres)
        self.index = RuleIndex()
        self.limiter = DeliveryLimiter(QuotaService(self.redis, self.clock.now))
        self.tenants: list[TenantContext] = [self.settings.owner_context()]
        self._severity: dict[tuple[str, str], str] = {}
        self._tasks: list[asyncio.Task[None]] = []
        self._dlq: AIOKafkaProducer | None = None
        self._consumer: EventConsumer[BeliefUpdatedPayload] | None = None

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"postgres": self.postgres.ping, "redis": self.redis.ping}

    async def reload_rules(self) -> None:
        for ctx in self.tenants:
            rows = await self.alerts.enabled_rules(ctx)
            self.index.replace_rules(
                ctx.tenant_id,
                [
                    Rule.parse(
                        r.rule_id,
                        r.expression,
                        severity=r.severity,  # type: ignore[arg-type]
                        cooldown=timedelta(seconds=r.cooldown_seconds),
                        scope=r.scope,
                    )
                    for r in rows
                ],
            )
            now = self.clock.now()
            positions = await self.trading.positions(ctx)
            self.index.set_scopes(
                ctx.tenant_id,
                watchlist=await self.watchlists.current(ctx, ctx.user_id, now),
                holdings=[str(p["symbol"]) for p in positions if p["quantity"]],
            )
            for r in rows:
                self._severity[(str(ctx.tenant_id), r.rule_id)] = r.severity
            stored = await self.alerts.states(ctx)
            # Only fill states the engine has not seen: its own newer state wins over the table.
            self.index.load_states(
                ctx.tenant_id,
                {
                    k: SubjectState(active=v.active, last_fired=v.last_fired)
                    for k, v in stored.items()
                    if not self._known(ctx, k)
                },
            )

    def _known(self, ctx: TenantContext, key: tuple[str, str]) -> bool:
        return self.index.has_state(ctx.tenant_id, key[0], key[1])

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.postgres.open()
        await self.producer.start()
        await self.reload_rules()
        self._dlq = AIOKafkaProducer(bootstrap_servers=self.settings.kafka_bootstrap_servers)
        await self._dlq.start()
        self._consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic="belief.updated",
            group_id="sentinel",
            payload_type=BeliefUpdatedPayload,
            idempotency=IdempotencyGuard(self.redis, group_id="sentinel-belief-updated"),
            dlq=DlqPublisher(self._dlq),
            clock=self.clock,
        )
        await self._consumer.start()
        self._tasks += [
            asyncio.create_task(self._consumer.run(self._on_belief)),
            asyncio.create_task(self._refresh_loop()),
        ]

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(RULE_REFRESH_SECONDS)
            try:
                await self.reload_rules()
            except Exception:  # noqa: BLE001 - keep the old rules; try again next time
                logger.exception("rule_reload_failed")

    async def _on_belief(self, envelope: EventEnvelope[BeliefUpdatedPayload]) -> None:
        p = envelope.payload
        causes = (f"belief:{p.symbol}:{p.horizon}:{p.as_of.isoformat()}:{p.version[:12]}",)
        alerts, changed = self.index.on_belief(
            p.symbol,
            p.horizon,
            p.probabilities,
            envelope.known_time,
            causes,
            no_edge=p.no_edge,
            top_keys=[(str(k), float(w)) for k, w in p.top_keys],
        )
        by_tenant = {c.tenant_id: c for c in self.tenants}
        for tenant_id, rule_id, subject, state in changed:
            await self.alerts.save_state(
                by_tenant[tenant_id], rule_id, subject, state.active, state.last_fired
            )
        for item in alerts:
            alert, ctx = item.alert, by_tenant[item.tenant_id]
            severity = self._severity.get((str(item.tenant_id), alert.rule_id), alert.severity)
            written = await self.alerts.insert_alert(
                ctx,
                alert_id=alert.alert_id,
                rule_id=alert.rule_id,
                subject=alert.subject,
                severity=severity,
                value=alert.value,
                fired_at=alert.fired_at,
                causes=list(alert.causes),
            )
            if not written:
                continue
            alerts_fired_total.labels(severity=severity).inc()
            if not await self.limiter.allow(ctx, item.tenant_id):
                alerts_digested_total.inc()  # recorded and visible, but not pushed (G-19)
                continue
            await self._announce(ctx, alert, severity)

    async def _announce(self, ctx: TenantContext, alert, severity: str) -> None:  # type: ignore[no-untyped-def]
        message = {
            "alert_id": alert.alert_id,
            "rule_id": alert.rule_id,
            "subject": alert.subject,
            "severity": severity,
            "value": alert.value,
            "fired_at": alert.fired_at.isoformat(),
            "causes": list(alert.causes),
        }
        try:
            await self.redis.publish("alerts", json.dumps(message))
            await self.producer.publish(
                "alert.triggered",
                AlertTriggeredPayload(
                    alert_id=alert.alert_id,
                    rule_id=alert.rule_id,
                    subject=alert.subject,
                    severity=severity,
                    value=alert.value,
                    fired_at=alert.fired_at,
                    causes=list(alert.causes),
                    tenant_id=str(ctx.tenant_id),
                ),
                symbol=alert.subject,
            )
        except Exception:  # noqa: BLE001 - the alert is already durably recorded
            logger.warning("alert_announce_failed", extra={"alert_id": alert.alert_id})

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._consumer is not None:
            await self._consumer.stop()
        if self._dlq is not None:
            await self._dlq.stop()
        await self.producer.stop()
        await self.redis.close()
        await self.postgres.close()


class AppStateProtocol(Protocol):
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def readiness_checks(self) -> dict[str, HealthCheck]: ...


def create_app(app_state: AppStateProtocol) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await app_state.start()
        try:
            yield
        finally:
            await app_state.stop()

    app = FastAPI(title="StockSense Sentinel", lifespan=lifespan)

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

    uvicorn.run(create_app(AppState()), host="0.0.0.0", port=8007)  # noqa: S104 - dev bind-all


if __name__ == "__main__":
    main()
