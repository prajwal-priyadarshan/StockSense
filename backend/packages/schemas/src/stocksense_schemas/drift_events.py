"""`drift.detected` payload (TRD §6.2): raised by the Auditor when a model's interval coverage
stays outside tolerance for consecutive windows."""

from __future__ import annotations

from datetime import date
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class DriftDetectedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "drift.detected"

    model: str
    horizon: int
    level: str
    coverage: float
    windows: int
    as_of: date
