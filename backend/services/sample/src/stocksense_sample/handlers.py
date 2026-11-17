"""Sample service business logic (PHASE-01 §6.11): consume `sample.created`, write a row to
`ledger.events`, emit `sample.processed`. Proves the platform pattern end to end.
"""

from __future__ import annotations

import json

from stocksense_data_access import BitemporalRepository
from stocksense_events import EventProducer
from stocksense_observability import counter
from stocksense_schemas import SampleCreatedPayload, SampleProcessedPayload
from stocksense_schemas.envelope import EventEnvelope

events_processed_total = counter(
    "events_processed_total", "events successfully processed by a consumer handler", ["topic"]
)


class SampleHandler:
    """Bound to one `EventConsumer[SampleCreatedPayload]` via `EventConsumer.run(handler)`."""

    def __init__(self, ledger_events: BitemporalRepository, producer: EventProducer) -> None:
        self._ledger_events = ledger_events
        self._producer = producer

    async def handle_sample_created(self, envelope: EventEnvelope[SampleCreatedPayload]) -> None:
        await self._ledger_events.insert_fact(
            {
                "event_id": envelope.event_id,
                "event_type": envelope.event_type,
                "schema_version": envelope.schema_version,
                "symbol": envelope.symbol,
                "valid_time": envelope.valid_time,
                "known_time": envelope.known_time,
                "producer": envelope.producer,
                "causation_id": envelope.causation_id,
                "correlation_id": envelope.correlation_id,
                "snapshot_id": envelope.snapshot_id,
                "trace": json.dumps(envelope.trace),
                "payload": envelope.payload.model_dump_json(),
            },
            # A redelivered event (e.g. the Redis idempotency key TTL'd out) must be a silent
            # no-op here, not a duplicate row or a spurious retry/DLQ (TRD §6.1: event_id is the
            # idempotency key; this is the durable half of that guarantee, per PHASE-01 §6.6.2).
            on_conflict="ON CONFLICT (event_id, known_time) DO NOTHING",
        )

        await self._producer.publish(
            "sample.processed",
            SampleProcessedPayload(
                source_event_id=envelope.event_id, message=envelope.payload.message
            ),
            symbol=envelope.symbol,
            correlation_id=envelope.correlation_id,
            causation_id=envelope.event_id,
        )

        events_processed_total.labels(topic="sample.created").inc()
