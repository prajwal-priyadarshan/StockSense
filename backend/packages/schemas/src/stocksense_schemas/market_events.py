"""Market data event payloads (TRD §6.2, PHASE-02)."""

from __future__ import annotations

from typing import ClassVar

from pydantic import AwareDatetime

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class TickPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "market.ticks"

    instrument_token: int
    ltp: float
    volume: int
    bid: float | None = None
    ask: float | None = None
    exchange_ts: AwareDatetime
    recv_ts: AwareDatetime  # tick-to-screen latency baseline (PHASE-02 §6.11)


class _BarPayloadBase(EventPayload):
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: float | None = None
    trades: int | None = None
    bar_start: AwareDatetime
    bar_end: AwareDatetime
    is_final: bool = True


@register_payload
class Bar1sPayload(_BarPayloadBase):
    EVENT_TYPE: ClassVar[str] = "market.bars.1s"


@register_payload
class Bar1mPayload(_BarPayloadBase):
    EVENT_TYPE: ClassVar[str] = "market.bars.1m"


@register_payload
class Bar1dPayload(_BarPayloadBase):
    EVENT_TYPE: ClassVar[str] = "market.bars.1d"


@register_payload
class SignalPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "market.signals"

    signal_type: str
    value: float
    threshold: float
    window: str
    z_score: float | None = None


@register_payload
class GapDetectedPayload(EventPayload):
    """Emitted when no tick arrives for an actively traded instrument for longer than the
    configured threshold during a session (PHASE-02 §6.4.4)."""

    EVENT_TYPE: ClassVar[str] = "market.gap.detected"

    instrument_token: int
    last_tick_at: AwareDatetime
    detected_at: AwareDatetime
    gap_seconds: float
