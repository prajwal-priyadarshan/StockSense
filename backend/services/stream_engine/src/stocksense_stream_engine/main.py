"""Stream engine entrypoint (PHASE-02 §6.5): consumes `market.ticks`, builds bars/features, and
exposes `/healthz`, `/readyz`, `/metrics`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_clock import LiveClock, load_holidays
from stocksense_config import Settings
from stocksense_data_access import BarsRepository, LiveStateStore, PostgresPool, RedisClient
from stocksense_events import DlqPublisher, EventConsumer, EventProducer, IdempotencyGuard
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    render_latest,
    run_checks,
)
from stocksense_schemas import TickPayload

from stocksense_stream_engine.handlers import StreamEngineHandler
from stocksense_stream_engine.writers import BarWriter, FeaturesWriter

SERVICE_NAME = "stream-engine"


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self.redis = RedisClient(self.settings.redis_url)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self._dlq_producer: AIOKafkaProducer | None = None
        self._consumer: EventConsumer[TickPayload] | None = None
        self._consumer_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)

        await self.postgres.open()
        await self.producer.start()

        self._dlq_producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.kafka_bootstrap_servers
        )
        await self._dlq_producer.start()

        bars_repo = BarsRepository(self.postgres)
        bar_writer = BarWriter(bars_repo)
        features_writer = FeaturesWriter(self.postgres)
        live_state = LiveStateStore(self.redis)
        handler = StreamEngineHandler(
            self.clock,
            self.producer,
            bar_writer,
            features_writer,
            live_state,
            bars_repo,
            holidays=load_holidays(),
        )

        self._consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic="market.ticks",
            group_id="stream-engine",
            payload_type=TickPayload,
            idempotency=IdempotencyGuard(self.redis, group_id="stream-engine"),
            dlq=DlqPublisher(self._dlq_producer),
            clock=self.clock,
        )
        await self._consumer.start()
        self._consumer_task = asyncio.create_task(self._consumer.run(handler.handle_tick))

    async def stop(self) -> None:
        if self._consumer_task is not None:
            self._consumer_task.cancel()
        if self._consumer is not None:
            await self._consumer.stop()
        if self._dlq_producer is not None:
            await self._dlq_producer.stop()
        await self.producer.stop()
        await self.redis.close()
        await self.postgres.close()

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"postgres": self.postgres.ping, "redis": self.redis.ping}


class AppStateProtocol(Protocol):
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def readiness_checks(self) -> dict[str, HealthCheck]: ...


def create_app(app_state: AppStateProtocol) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await app_state.start()
        try:
            yield
        finally:
            await app_state.stop()

    app = FastAPI(title="StockSense Stream Engine", lifespan=lifespan)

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

    app = create_app(AppState())
    uvicorn.run(app, host="0.0.0.0", port=8001)  # noqa: S104 - dev/container bind-all is intended


if __name__ == "__main__":
    main()
