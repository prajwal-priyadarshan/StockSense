"""Minimal events (`sample.created` / `sample.processed`) kept as the fixture the event-bus
tests (envelope, producer, consumer, dead-letter queue, replay) build on. No service publishes or
consumes them any more; the sample service they were written for was removed.
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class SampleCreatedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "sample.created"

    message: str


@register_payload
class SampleProcessedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "sample.processed"

    source_event_id: uuid.UUID
    message: str
