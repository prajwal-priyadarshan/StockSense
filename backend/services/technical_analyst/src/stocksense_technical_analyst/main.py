"""Technical Analyst entrypoint (E-20): consumes `market.signals`, maps each to evidence through
the table in `mapping.py`, stores it in `ledger.evidence` (idempotent on its id) and publishes
`evidence.created` for the belief engine. Serves `/healthz`, `/readyz`, `/metrics`.

The evidence types it produces have no fitted likelihood ratios yet, so the engine treats them as
neutral until a table is fitted from recorded sessions: this service makes intraday evidence
visible and traceable without yet letting it move a belief.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_clock import IST, LiveClock
from stocksense_config import Settings
from stocksense_data_access import PostgresPool, RedisClient
from stocksense_data_access.belief_repo import BeliefRepository, EvidenceRow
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
from stocksense_schemas import EvidenceCreatedPayload, SignalPayload
from stocksense_schemas.envelope import EventEnvelope

from stocksense_technical_analyst.mapping import evidence_for

logger = get_logger(__name__)

SERVICE_NAME = "technical-analyst"
signals_mapped_total = counter(
    "technical_signals_mapped", "Market signals by outcome", ["signal", "outcome"]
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
        self._tasks: list[asyncio.Task[None]] = []
        self._dlq: AIOKafkaProducer | None = None
        self._consumer: EventConsumer[SignalPayload] | None = None

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        return {"postgres": self.postgres.ping, "redis": self.redis.ping}

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.postgres.open()
        await self.producer.start()
        self._dlq = AIOKafkaProducer(bootstrap_servers=self.settings.kafka_bootstrap_servers)
        await self._dlq.start()
        self._consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic="market.signals",
            group_id="technical-analyst",
            payload_type=SignalPayload,
            idempotency=IdempotencyGuard(self.redis, group_id="technical-analyst-signals"),
            dlq=DlqPublisher(self._dlq),
            clock=self.clock,
        )
        await self._consumer.start()
        self._tasks.append(asyncio.create_task(self._consumer.run(self._on_signal)))

    async def _on_signal(self, envelope: EventEnvelope[SignalPayload]) -> None:
        p = envelope.payload
        if envelope.symbol is None:
            return
        at = envelope.valid_time
        session = at.astimezone(IST).date()
        mapped = evidence_for(
            p.signal_type,
            p.value,
            p.threshold,
            p.z_score,
            symbol=envelope.symbol,
            session=session,
            at=at,
        )
        if mapped is None:
            signals_mapped_total.labels(signal=p.signal_type, outcome="ignored").inc()
            return
        await BeliefRepository(self.postgres).insert_evidence(
            [
                EvidenceRow(
                    evidence_id=mapped.evidence_id,
                    symbol=envelope.symbol,
                    evidence_key=mapped.evidence_key,
                    evidence_type=mapped.evidence_type,
                    strength=mapped.strength,
                    source="technical",
                    cluster_id=mapped.cluster_id,
                    valid_date=session,
                    known_time=envelope.known_time,
                    half_life_sessions=mapped.half_life_sessions,
                )
            ]
        )
        await self.producer.publish(
            "evidence.created",
            EvidenceCreatedPayload(
                evidence_id=mapped.evidence_id,
                symbol=envelope.symbol,
                evidence_key=mapped.evidence_key,
                evidence_type=mapped.evidence_type,
                strength=mapped.strength,
                source="technical",
                cluster_id=mapped.cluster_id,
                valid_date=session,
                half_life_sessions=mapped.half_life_sessions,
            ),
            symbol=envelope.symbol,
            causation_id=envelope.event_id,
        )
        signals_mapped_total.labels(signal=p.signal_type, outcome="evidence").inc()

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

    app = FastAPI(title="StockSense Technical Analyst", lifespan=lifespan)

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

    uvicorn.run(create_app(AppState()), host="0.0.0.0", port=8008)  # noqa: S104 - dev bind-all


if __name__ == "__main__":
    main()
