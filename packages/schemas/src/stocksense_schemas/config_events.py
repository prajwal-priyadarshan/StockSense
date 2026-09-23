"""`config.changed` payload (TRD §6.2) — emitted whenever a runtime-tunable setting changes."""

from __future__ import annotations

from typing import ClassVar

from pydantic import JsonValue

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class ConfigChangedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "config.changed"

    key: str
    old: JsonValue = None
    new: JsonValue = None
    actor: str
