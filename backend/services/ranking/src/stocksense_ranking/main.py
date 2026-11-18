"""Ranking service entrypoint (E-43): consumes `belief.updated`, keeps the five lists current in
Redis, publishes `screener.updated`, and serves `/healthz`, `/readyz`, `/metrics`.

It seeds itself from `projection.belief_state_current`, so a restart has lists immediately instead
of waiting for the next belief.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import PostgresPool, RedisClient
from stocksense_data_access.belief_repo import BeliefRepository
from stocksense_events import DlqPublisher, EventConsumer, EventProducer, IdempotencyGuard
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    get_logger,
    render_latest,
    run_checks,
)
from stocksense_schemas import BeliefUpdatedPayload, ScreenerUpdatedPayload
from stocksense_schemas.envelope import EventEnvelope

from stocksense_ranking.lists import BeliefView
from stocksense_ranking.service import RankingService

logger = get_logger(__name__)

SERVICE_NAME = "ranking"
DIRTY_CHECK_SECONDS = 2.0
FULL_RECOMPUTE_SECONDS = 60.0


def view_from_row(row: dict[str, Any]) -> BeliefView:
    return BeliefView(
        symbol=row["symbol"],
        horizon=int(row["horizon"]),
        probabilities=dict(row["probabilities"]),
        no_edge=bool(row["no_edge"]),
        no_edge_reasons=tuple(row["no_edge_reasons"]),
        top_keys=tuple((str(k), float(w)) for k, w in row["top_keys"]),
        challenge_checks=tuple(row.get("challenge_checks", ())),
        total_weight=float(row["total_weight"]),
        computed_at=row["computed_at"],
    )


class _Announcer:
    def __init__(self, producer: EventProducer) -> None:
        self._producer = producer

    async def announce(
        self, name: str, horizon: int, symbols: list[str], computed_at: datetime
    ) -> None:
        await self._producer.publish(
            "screener.updated",
            ScreenerUpdatedPayload(
                list_name=name, horizon=horizon, items=symbols, computed_at=computed_at
            ),
        )


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self.service = RankingService(self.redis, _Announcer(self.producer), self.clock)
        self._tasks: list[asyncio.Task[None]] = []
        self._dlq: AIOKafkaProducer | None = None
        self._consumer: EventConsumer[BeliefUpdatedPayload] | None = None

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"postgres": self.postgres.ping, "redis": self.redis.ping}

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.postgres.open()
        await self.producer.start()
        for row in await BeliefRepository(self.postgres).current_belief_states():
            self.service.on_belief(view_from_row(row))
        await self.service.recompute()
        self._dlq = AIOKafkaProducer(bootstrap_servers=self.settings.kafka_bootstrap_servers)
        await self._dlq.start()
        self._consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic="belief.updated",
            group_id="ranking",
            payload_type=BeliefUpdatedPayload,
            idempotency=IdempotencyGuard(self.redis, group_id="ranking-belief-updated"),
            dlq=DlqPublisher(self._dlq),
            clock=self.clock,
        )
        await self._consumer.start()
        self._tasks += [
            asyncio.create_task(self._consumer.run(self._on_belief)),
            asyncio.create_task(self._loop(DIRTY_CHECK_SECONDS, self.service.recompute_if_dirty)),
            asyncio.create_task(self._loop(FULL_RECOMPUTE_SECONDS, self.service.recompute)),
        ]

    async def _on_belief(self, envelope: EventEnvelope[BeliefUpdatedPayload]) -> None:
        p = envelope.payload
        self.service.on_belief(
            BeliefView(
                symbol=p.symbol,
                horizon=p.horizon,
                probabilities=p.probabilities,
                no_edge=p.no_edge,
                no_edge_reasons=tuple(p.no_edge_reasons),
                top_keys=tuple((str(k), float(w)) for k, w in p.top_keys),
                challenge_checks=tuple(p.challenge_checks),
                total_weight=p.total_weight,
                computed_at=p.computed_at,
            )
        )

    async def _loop(self, seconds: float, fn: Any) -> None:
        while True:
            await asyncio.sleep(seconds)
            try:
                await fn()
            except Exception:  # noqa: BLE001 - the next tick retries
                logger.exception("ranking_tick_failed")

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

    app = FastAPI(title="StockSense Ranking", lifespan=lifespan)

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

    uvicorn.run(create_app(AppState()), host="0.0.0.0", port=8006)  # noqa: S104 - dev bind-all


if __name__ == "__main__":
    main()
