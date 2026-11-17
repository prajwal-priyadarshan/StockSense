"""Belief engine entrypoint (E-01): consumes `evidence.created`, `challenge.raised` and
`reliability.updated`, runs the decay tick, and serves `/healthz`, `/readyz`, `/metrics`.

It starts by rebuilding its state from the ledger (the same code the `rebuild_beliefs` script
uses), so a restart loses nothing. Until the first likelihood-ratio table has been fitted it has
nothing to work with and reports not ready, retrying once a minute.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol

from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from stocksense_agents.skeptic import Challenge
from stocksense_clock import IST, LiveClock
from stocksense_config import Settings
from stocksense_data_access import PostgresPool, RedisClient
from stocksense_data_access.belief_hot_copy import BeliefHotCopy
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
from stocksense_schemas import (
    ChallengeRaisedPayload,
    EvidenceCreatedPayload,
    ReliabilityUpdatedPayload,
)
from stocksense_schemas.envelope import EventEnvelope

from stocksense_belief_engine.loader import rebuild_state
from stocksense_belief_engine.outputs import LedgerOutputs
from stocksense_belief_engine.service import BeliefEngineService, challenge_id_for
from stocksense_belief_engine.state import BeliefState, LiveEvidence

logger = get_logger(__name__)

SERVICE_NAME = "belief-engine"
PRODUCTION = Path(__file__).resolve().parents[4] / "replay" / "models" / "production.json"
DECAY_SECONDS = float(os.environ.get("BELIEF_DECAY_SECONDS", "900"))
FLUSH_SECONDS = 1.0
RETRY_SECONDS = 60.0


class AppState:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings if settings is not None else Settings()
        self.clock = LiveClock()
        self.redis = RedisClient(self.settings.redis_url)
        self.postgres = PostgresPool(self.settings.postgres_dsn)
        self.producer = EventProducer(
            self.settings.kafka_bootstrap_servers, SERVICE_NAME, self.clock
        )
        self.service: BeliefEngineService | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._dlq_producer: AIOKafkaProducer | None = None
        self._consumers: list[EventConsumer] = []  # type: ignore[type-arg]

    @property
    def ready(self) -> bool:
        return self.service is not None

    async def readiness_checks(self) -> dict[str, HealthCheck]:
        async def engine_loaded() -> None:
            if self.service is None:
                raise RuntimeError("no fitted likelihood-ratio table yet")

        return {"postgres": self.postgres.ping, "redis": self.redis.ping, "state": engine_loaded}

    async def _rebuild(self) -> BeliefState | None:
        now = self.clock.now()
        return await rebuild_state(
            self.postgres,
            as_of=now.astimezone(IST).date(),
            known_before=now,
            production_path=PRODUCTION,
        )

    async def start(self) -> None:
        configure_logging(SERVICE_NAME, self.settings.stocksense_env.value)
        configure_tracing(SERVICE_NAME, self.settings.otel_exporter_otlp_traces_endpoint)
        await self.postgres.open()
        await self.producer.start()
        self._dlq_producer = AIOKafkaProducer(
            bootstrap_servers=self.settings.kafka_bootstrap_servers
        )
        await self._dlq_producer.start()
        self._tasks.append(asyncio.create_task(self._boot()))

    async def _boot(self) -> None:
        while True:
            state = await self._rebuild()
            if state is not None:
                break
            logger.warning("belief_engine_waiting_for_first_fit")
            await asyncio.sleep(RETRY_SECONDS)
        outputs = LedgerOutputs(
            BeliefRepository(self.postgres), BeliefHotCopy(self.redis), self.producer
        )
        self.service = BeliefEngineService(state, outputs, self.clock, self._rebuild)
        logger.info("belief_engine_ready", extra={"symbols": len(state.symbols)})
        await self.service.decay(trigger="startup")
        self._tasks.append(asyncio.create_task(self._decay_loop()))
        self._tasks.append(asyncio.create_task(self._flush_loop()))
        await self._start_consumers()

    async def _decay_loop(self) -> None:
        while True:
            await asyncio.sleep(DECAY_SECONDS)
            try:
                assert self.service is not None
                await self.service.decay()
            except Exception:  # noqa: BLE001 - a failed tick is retried on the next one
                logger.exception("decay_tick_failed")

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(FLUSH_SECONDS)
            try:
                assert self.service is not None
                await self.service.flush_pending()
            except Exception:  # noqa: BLE001
                logger.exception("flush_pending_failed")

    def _consumer(self, topic: str, payload_type):  # type: ignore[no-untyped-def]
        assert self._dlq_producer is not None
        consumer = EventConsumer(
            brokers=self.settings.kafka_bootstrap_servers,
            topic=topic,
            group_id="belief-engine",
            payload_type=payload_type,
            idempotency=IdempotencyGuard(self.redis, group_id=f"belief-engine-{topic}"),
            dlq=DlqPublisher(self._dlq_producer),
            clock=self.clock,
        )
        self._consumers.append(consumer)
        return consumer

    async def _start_consumers(self) -> None:
        for topic, payload_type, handler in (
            ("evidence.created", EvidenceCreatedPayload, self._on_evidence),
            ("challenge.raised", ChallengeRaisedPayload, self._on_challenge),
            ("reliability.updated", ReliabilityUpdatedPayload, self._on_reliability),
        ):
            consumer = self._consumer(topic, payload_type)
            await consumer.start()
            self._tasks.append(asyncio.create_task(consumer.run(handler)))

    async def _on_evidence(self, envelope: EventEnvelope[EvidenceCreatedPayload]) -> None:
        assert self.service is not None
        p = envelope.payload
        await self.service.on_evidence(
            LiveEvidence(
                evidence_id=p.evidence_id,
                symbol=p.symbol,
                key=p.evidence_key,
                evidence_type=p.evidence_type,
                strength=p.strength,
                source=p.source,
                cluster_id=p.cluster_id,
                valid_date=p.valid_date,
                known_time=envelope.known_time,
                half_life_sessions=p.half_life_sessions,
            )
        )

    async def _on_challenge(self, envelope: EventEnvelope[ChallengeRaisedPayload]) -> None:
        assert self.service is not None
        p = envelope.payload
        factor = p.factor if p.factor is not None else 1.0
        challenge = Challenge(p.check, p.action, tuple(p.target_keys), factor)  # type: ignore[arg-type]
        await self.service.on_challenge(
            p.symbol,
            p.challenge_id
            or challenge_id_for(p.symbol, p.check, tuple(p.target_keys), self.service.today()),
            challenge,
            envelope.known_time,
        )

    async def _on_reliability(self, envelope: EventEnvelope[ReliabilityUpdatedPayload]) -> None:
        assert self.service is not None
        await self.service.on_reliability_updated()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for consumer in self._consumers:
            await consumer.stop()
        if self._dlq_producer is not None:
            await self._dlq_producer.stop()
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

    app = FastAPI(title="StockSense Belief Engine", lifespan=lifespan)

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

    uvicorn.run(create_app(AppState()), host="0.0.0.0", port=8005)  # noqa: S104 - dev bind-all


if __name__ == "__main__":
    main()
