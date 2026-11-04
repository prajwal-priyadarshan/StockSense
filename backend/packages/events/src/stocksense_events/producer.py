"""Event producer: builds the envelope, injects the trace context, publishes (PHASE-01 §6.6.1)."""

from __future__ import annotations

import uuid
from datetime import datetime

from aiokafka import AIOKafkaProducer
from stocksense_clock import Clock
from stocksense_schemas.envelope import EventEnvelope, PayloadT, build_envelope

from stocksense_events.tracing import inject_current_trace


class EventProducer:
    """Publishes typed event payloads onto Redpanda, partitioned by `symbol` where given."""

    def __init__(self, brokers: str, service_name: str, clock: Clock) -> None:
        self._brokers = brokers
        self._service_name = service_name
        self._clock = clock
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        if self._producer is None:
            self._producer = AIOKafkaProducer(bootstrap_servers=self._brokers)
            await self._producer.start()

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    async def publish(
        self,
        topic: str,
        payload: PayloadT,
        *,
        symbol: str | None = None,
        valid_time: datetime | None = None,
        correlation_id: uuid.UUID | None = None,
        causation_id: uuid.UUID | None = None,
        snapshot_id: str | None = None,
        confirm_delivery: bool = True,
    ) -> EventEnvelope[PayloadT]:
        """Build an envelope around `payload`, publish it to `topic`, and return it.

        `confirm_delivery=True` (the default) waits for the broker's ack before returning; pass
        `False` for fire-and-forget publishing where the caller doesn't need that guarantee.
        """
        if self._producer is None:
            raise RuntimeError("EventProducer is not started; call start() first")

        envelope = build_envelope(
            payload,
            producer=self._service_name,
            known_time=self._clock.now(),
            valid_time=valid_time,
            symbol=symbol,
            correlation_id=correlation_id,
            causation_id=causation_id,
            snapshot_id=snapshot_id,
            trace=inject_current_trace(),
        )

        value = envelope.model_dump_json().encode("utf-8")
        # Use the envelope's normalised symbol (e.g. "infy" -> "INFY"), not the raw argument, so
        # the partition key always matches what's actually stored on the event.
        key = envelope.symbol.encode("utf-8") if envelope.symbol else None
        if confirm_delivery:
            await self._producer.send_and_wait(topic, value=value, key=key)
        else:
            await self._producer.send(topic, value=value, key=key)
        return envelope

    async def publish_raw(
        self, topic: str, value: bytes, *, key: bytes | None = None, confirm_delivery: bool = True
    ) -> None:
        """Publish pre-serialized bytes verbatim, with no envelope built around them.

        For the replay player (`replay/player.py`), which re-publishes a *recorded* envelope
        byte-for-byte into an isolated topic — building a new envelope here would mint a new
        `event_id`/`known_time`, defeating replay determinism.
        """
        if self._producer is None:
            raise RuntimeError("EventProducer is not started; call start() first")
        if confirm_delivery:
            await self._producer.send_and_wait(topic, value=value, key=key)
        else:
            await self._producer.send(topic, value=value, key=key)
