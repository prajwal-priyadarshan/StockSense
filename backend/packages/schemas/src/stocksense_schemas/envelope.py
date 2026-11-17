"""The event envelope every StockSense event shares (TRD §6.1, ARCHITECTURE §3.6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import ClassVar, Generic, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from stocksense_domain import Symbol
from stocksense_domain._uuid7 import uuid7


class EventPayload(BaseModel):
    """Base class for a type-specific event payload.

    Concrete subclasses set `EVENT_TYPE` (e.g. `"sample.created"`) and, when it differs from the
    default, `SCHEMA_VERSION`. Additive field changes keep the same `SCHEMA_VERSION`; breaking
    changes must increment it (TRD §6.4) — enforced by `compat.py` / `export.py --check`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    EVENT_TYPE: ClassVar[str]
    SCHEMA_VERSION: ClassVar[int] = 1
    # True for class T events (one workspace's data): they must carry a non-empty `tenant_id`, and
    # consumers refuse them without one. Class S events must not carry a tenant at all. A test
    # enforces both over every registered payload (REMAINING-WORK L-02, A-54).
    TENANT_SCOPED: ClassVar[bool] = False


PayloadT = TypeVar("PayloadT", bound=EventPayload)


class EventEnvelope(BaseModel, Generic[PayloadT]):
    """The envelope wrapping every event payload on the bus (TRD §6.1).

    Always deserialize through the *parametrized* alias for the payload you expect, e.g.
    `EventEnvelope[TickPayload].model_validate_json(raw)` — calling `model_validate_json` on the
    bare `EventEnvelope` (or on `type(some_envelope)`, which is the same bare class) validates
    `payload` against `EventPayload` itself, whose `extra="forbid"` then rejects every one of the
    concrete payload's own fields as unexpected.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: uuid.UUID = Field(default_factory=uuid7)
    event_type: str
    schema_version: int
    symbol: str | None = None
    valid_time: AwareDatetime
    known_time: AwareDatetime
    producer: str
    causation_id: uuid.UUID | None = None
    correlation_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    snapshot_id: str | None = None
    trace: dict[str, str] = Field(default_factory=dict)
    payload: PayloadT

    @field_validator("event_id")
    @classmethod
    def _event_id_must_be_uuid7(cls, value: uuid.UUID) -> uuid.UUID:
        if value.version != 7:
            raise ValueError(f"event_id must be a UUIDv7, got version {value.version}")
        return value

    @field_validator("symbol")
    @classmethod
    def _normalise_symbol(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return Symbol.parse(value).value


def build_envelope(
    payload: PayloadT,
    *,
    producer: str,
    known_time: datetime,
    valid_time: datetime | None = None,
    symbol: str | None = None,
    correlation_id: uuid.UUID | None = None,
    causation_id: uuid.UUID | None = None,
    snapshot_id: str | None = None,
    trace: dict[str, str] | None = None,
) -> EventEnvelope[PayloadT]:
    """Build an envelope around `payload`, filling `event_type`/`schema_version` from it."""
    envelope = EventEnvelope(
        event_type=payload.EVENT_TYPE,
        schema_version=payload.SCHEMA_VERSION,
        symbol=symbol,
        valid_time=valid_time if valid_time is not None else known_time,
        known_time=known_time,
        producer=producer,
        causation_id=causation_id,
        correlation_id=correlation_id if correlation_id is not None else uuid.uuid4(),
        snapshot_id=snapshot_id,
        trace=trace if trace is not None else {},
        payload=payload,
    )
    return envelope
