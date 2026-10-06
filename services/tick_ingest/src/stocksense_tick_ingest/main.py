"""Tick ingestor entrypoint (PHASE-02 §6.4): connects to the broker feed, normalises and
publishes ticks, detects gaps, and exposes `/healthz`, `/readyz`, `/metrics`.

The feed comes from `MARKET_DATA_PROVIDER` (default `angelone`, free; `kite` is the paid option,
ADR-0012). Without that provider's credentials configured, or if login is rejected, this starts in
health-only mode (no feed connection attempted) — the expected state until a real broker account
is wired up; see PHASE-02's outcome log.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import (
    InstrumentsRepository,
    PostgresPool,
    RedisClient,
    UniversesRepository,
    WatchlistRepository,
)
from stocksense_events import DlqPublisher, EventConsumer, EventProducer, IdempotencyGuard
from stocksense_market_data import TickFeed
from stocksense_observability import (
    HealthCheck,
    configure_logging,
    configure_tracing,
    get_logger,
    render_latest,
    run_checks,
)
from stocksense_schemas import ViewSubscriptionsPayload

from stocksense_tick_ingest.feed_factory import build_feed
from stocksense_tick_ingest.feed_status import (
    report_feed_status,
    startup_feed_status,
    write_feed_status,
)
from stocksense_tick_ingest.gap_detector import GapDetector
from stocksense_tick_ingest.handlers import TickIngestHandler
from stocksense_tick_ingest.subscription_manager import SubscriptionManager
from stocksense_tick_ingest.subscription_sync import SubscriptionSync, handle_view_subscriptions

logger = get_logger(__name__)

SERVICE_NAME = "tick-ingest"
GAP_THRESHOLD = timedelta(seconds=30)
GAP_CHECK_INTERVAL_SECONDS = 10.0
SUBSCRIPTION_REFRESH_SECONDS = 60.0
UNIVERSE_NAMES = {"T1": "watchlist", "T2": "nifty50", "T3": "nifty500"}
# Single-user v1 (TRD §7.1); same sentinel the gateway uses for `app.watchlists`.
DEFAULT_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self.subscription_manager = SubscriptionManager()
        self.gap_detector = GapDetector(GAP_THRESHOLD)
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self._connection: TickFeed | None = None
        self._sync: SubscriptionSync | None = None
        self._instrument_to_symbol: dict[int, str] = {}
        self._tasks: list[asyncio.Task[None]] = []
        self._dlq_producer: AIOKafkaProducer | None = None
        self._view_consumer: EventConsumer[ViewSubscriptionsPayload] | None = None
        self._startup_feed_status = "down"

    def _current_feed_status(self) -> str:
        if self._connection is None:
            return self._startup_feed_status
        return self._connection.status

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.producer.start()
        self._tasks.append(
            asyncio.create_task(
                report_feed_status(self.redis, self._current_feed_status, self.clock)
            )
        )

        self._connection = await build_feed(self.settings, self.clock)
        if self._connection is None:
            # health-only mode: no usable broker credentials, or the login was rejected
            self._startup_feed_status = startup_feed_status(self.settings)
            return
        handler = TickIngestHandler(
            self.clock,
            self.producer,
            self.gap_detector,
            archive=None,
            instrument_to_symbol=self._instrument_to_symbol,
        )
        await self.postgres.open()
        self._sync = SubscriptionSync(
            self.clock,
            self.subscription_manager,
            self._connection,
            UniversesRepository(self.postgres),
            WatchlistRepository(self.postgres),
            InstrumentsRepository(self.postgres),
            self._instrument_to_symbol,
            universe_name=UNIVERSE_NAMES.get(self.settings.universe_tier, "nifty50"),
            user_id=DEFAULT_USER_ID,
        )
        self._connection.start()
        self._tasks.append(asyncio.create_task(self._periodic_subscription_refresh()))
        self._tasks.append(asyncio.create_task(self._consume_ticks(handler)))
        self._tasks.append(asyncio.create_task(self._periodic_gap_check(handler)))

        self._dlq_producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.kafka_bootstrap_servers
        )
        await self._dlq_producer.start()
        self._view_consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic="view.subscriptions",
            group_id="tick-ingest",
            payload_type=ViewSubscriptionsPayload,
            idempotency=IdempotencyGuard(self.redis, group_id="tick-ingest-view-subscriptions"),
            dlq=DlqPublisher(self._dlq_producer),
            clock=self.clock,
        )
        await self._view_consumer.start()
        self._tasks.append(asyncio.create_task(self._consume_view_subscriptions()))

    async def _consume_view_subscriptions(self) -> None:
        assert self._view_consumer is not None
        await self._view_consumer.run(
            lambda envelope: handle_view_subscriptions(envelope, self.subscription_manager)
        )

    async def _consume_ticks(self, handler: TickIngestHandler) -> None:
        assert self._connection is not None
        async for batch in self._connection.ticks():
            await handler.handle_batch(batch)

    async def _periodic_subscription_refresh(self) -> None:
        assert self._sync is not None
        while True:
            try:
                await self._sync.refresh()
            except Exception:  # noqa: BLE001 - keep the loop alive; retried next interval
                logger.exception("subscription_refresh_failed")
            await asyncio.sleep(SUBSCRIPTION_REFRESH_SECONDS)

    async def _periodic_gap_check(self, handler: TickIngestHandler) -> None:
        while True:
            await asyncio.sleep(GAP_CHECK_INTERVAL_SECONDS)
            await handler.check_gaps()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._connection is not None:
            self._connection.stop()
        if self._view_consumer is not None:
            await self._view_consumer.stop()
        if self._dlq_producer is not None:
            await self._dlq_producer.stop()
        await self.producer.stop()
        await self.postgres.close()
        try:
            await write_feed_status(
                self.redis, "down", self.clock
            )  # never report a dead feed as up
        except Exception:  # noqa: BLE001 - shutdown must finish even if Redis is unreachable
            logger.exception("feed_status_write_failed")
        await self.redis.close()

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"redis": self.redis.ping, "postgres": self.postgres.ping}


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

    app = FastAPI(title="StockSense Tick Ingestor", lifespan=lifespan)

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
    uvicorn.run(app, host="0.0.0.0", port=8002)  # noqa: S104 - dev/container bind-all is intended


if __name__ == "__main__":
    main()
