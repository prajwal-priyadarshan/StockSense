"""Registry of every known event payload type, keyed by `event_type` (TRD §6.4, schema evolution).

`export.py` walks this registry to produce/check `packages/schemas/exported/*.json`.
"""

from __future__ import annotations

from stocksense_schemas.envelope import EventPayload

_REGISTRY: dict[str, type[EventPayload]] = {}


def register_payload(cls: type[EventPayload]) -> type[EventPayload]:
    """Class decorator: register a payload type under its `EVENT_TYPE` for schema export."""
    existing = _REGISTRY.get(cls.EVENT_TYPE)
    if existing is not None and existing is not cls:
        raise ValueError(
            f"event_type {cls.EVENT_TYPE!r} already registered to {existing!r}, cannot also "
            f"register {cls!r}"
        )
    _REGISTRY[cls.EVENT_TYPE] = cls
    return cls


def registered_payloads() -> dict[str, type[EventPayload]]:
    """A copy of the registry: `event_type -> payload class`."""
    return dict(_REGISTRY)
