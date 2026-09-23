"""WebSocket protocol messages (TRD §7.3).

Only `quote`/`status`/`resync_required` are actually produced in Phase 02's scope (belief,
screener, alert and order data don't exist until later phases) — the others are defined now so
the wire shape is fixed once and doesn't change out from under already-connected clients later.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SubscribeMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["subscribe"] = "subscribe"
    channels: list[str]
    last_seq: int | None = None


class UnsubscribeMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["unsubscribe"] = "unsubscribe"
    channels: list[str]


class PingMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["ping"] = "ping"


class QuoteMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["quote"] = "quote"
    seq: int
    ts: str
    symbol: str
    ltp: float
    chg: float
    vol: int
    indicators: dict[str, float] = {}


class ScreenerMessage(BaseModel):
    # `list` is the wire field name (TRD §7.3: `screener {list, items[]}`); aliased since `list`
    # shadows the builtin type and confuses static analysis as a bare attribute name.
    model_config = ConfigDict(frozen=True, populate_by_name=True)
    type: Literal["screener"] = "screener"
    seq: int
    ts: str
    list_name: str = Field(alias="list")
    items: list[str]


class StatusMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["status"] = "status"
    seq: int
    ts: str
    feed: str
    market: str


class ResyncRequiredMessage(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["resync_required"] = "resync_required"
    seq: int
    ts: str
