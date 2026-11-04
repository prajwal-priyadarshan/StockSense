"""Test-only events (`sample.created` / `sample.processed`) proving the platform pattern
end-to-end (PHASE-01 §6.11): a producer emits `sample.created`, `services/sample` consumes it
idempotently and emits `sample.processed`.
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
