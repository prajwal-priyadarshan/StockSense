"""Event consumer: validation, idempotency, tracing, retry-with-backoff, DLQ (PHASE-01 §6.6.2).

Offsets are committed after a record is fully handled — successfully, permanently failed to the
DLQ, or recognised as a duplicate — never before, so a crash mid-handler is safe to reprocess.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Generic

from aiokafka import AIOKafkaConsumer, ConsumerRecord
from pydantic import ValidationError
from stocksense_clock import Clock
from stocksense_observability import get_logger, get_tracer
from stocksense_schemas.envelope import EventEnvelope, PayloadT

from stocksense_events.dlq import DlqPublisher
from stocksense_events.idempotency import IdempotencyGuard
from stocksense_events.tracing import extract_trace_context

logger = get_logger(__name__)
tracer = get_tracer(__name__)

Handler = Callable[[EventEnvelope[PayloadT]], Awaitable[None]]


class EventConsumer(Generic[PayloadT]):
    """Consumes one topic under one consumer group, with idempotency, retry, DLQ and tracing."""

    def __init__(
        self,
        *,
        brokers: str,
        topic: str,
        group_id: str,
        payload_type: type[PayloadT],
        idempotency: IdempotencyGuard,
        dlq: DlqPublisher,
        clock: Clock,
        max_retries: int = 3,
        base_backoff_seconds: float = 0.5,
    ) -> None:
        self._brokers = brokers
        self._topic = topic
        self._group_id = group_id
        self._payload_type = payload_type
        self._idempotency = idempotency
        self._dlq = dlq
        self._clock = clock
        self._max_retries = max_retries
        self._base_backoff_seconds = base_backoff_seconds
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self) -> None:
        if self._consumer is None:
            self._consumer = AIOKafkaConsumer(
                self._topic,
                bootstrap_servers=self._brokers,
                group_id=self._group_id,
                enable_auto_commit=False,
            )
            await self._consumer.start()

    async def stop(self) -> None:
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None

    async def run(self, handler: Handler[PayloadT]) -> None:
        """Consume forever, calling `handler(envelope)` for each new, non-duplicate event."""
        if self._consumer is None:
            raise RuntimeError("EventConsumer is not started; call start() first")
        async for record in self._consumer:
            await self._process_record(record, handler)

    async def _process_record(self, record: ConsumerRecord, handler: Handler[PayloadT]) -> None:
        payload_type = self._payload_type
        try:
            # mypy can't type-check subscripting a generic pydantic model with a runtime `type[T]`
            # value; it works correctly at runtime (pydantic builds the concrete model on demand).
            envelope_cls = EventEnvelope[payload_type]  # type: ignore[valid-type]
            envelope: EventEnvelope[PayloadT] = envelope_cls.model_validate_json(record.value)
        except ValidationError as exc:
            logger.error("invalid_envelope", extra={"topic": self._topic, "error": str(exc)})
            await self._dlq.send(
                self._topic,
                record.value,
                reason=f"validation_error: {exc}",
                failed_at=self._clock.now(),
            )
            await self._commit()
            return

        if payload_type.TENANT_SCOPED and not getattr(envelope.payload, "tenant_id", None):
            # A workspace's event without its workspace cannot be routed safely: refuse it.
            logger.error("tenant_event_without_tenant", extra={"topic": self._topic})
            await self._dlq.send(
                self._topic,
                record.value,
                reason="tenant_scoped event has no tenant_id",
                failed_at=self._clock.now(),
            )
            await self._commit()
            return

        if not await self._idempotency.is_new(str(envelope.event_id)):
            logger.info("duplicate_event_skipped", extra={"event_id": str(envelope.event_id)})
            await self._commit()
            return

        context = extract_trace_context(envelope.trace)
        with tracer.start_as_current_span(f"consume {self._topic}", context=context):
            await self._handle_with_retry(envelope, handler, record.value)

    async def _handle_with_retry(
        self, envelope: EventEnvelope[PayloadT], handler: Handler[PayloadT], raw_value: bytes
    ) -> None:
        attempt = 0
        while True:
            try:
                await handler(envelope)
            except Exception as exc:  # noqa: BLE001 - any handler failure is retried, then DLQ'd
                attempt += 1
                if attempt > self._max_retries:
                    logger.error(
                        "handler_failed_sending_to_dlq",
                        extra={"event_id": str(envelope.event_id), "error": str(exc)},
                    )
                    await self._dlq.send(
                        self._topic, raw_value, reason=str(exc), failed_at=self._clock.now()
                    )
                    await self._commit()
                    return
                backoff = self._base_backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "handler_failed_retrying",
                    extra={
                        "event_id": str(envelope.event_id),
                        "attempt": attempt,
                        "error": str(exc),
                    },
                )
                await asyncio.sleep(backoff)
            else:
                await self._commit()
                return

    async def _commit(self) -> None:
        if self._consumer is None:
            raise RuntimeError("EventConsumer is not started")
        await self._consumer.commit()
