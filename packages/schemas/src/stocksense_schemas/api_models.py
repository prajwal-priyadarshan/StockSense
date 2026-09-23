"""REST API request/response models for the gateway v0 (TRD §7.1, PHASE-02 §6.8).

Deliberately separate from `market_events.py`'s event payloads even though some fields overlap:
the event bus schema (versioned per TRD §6.4) and the `/v1` REST contract evolve independently,
and sharing models would silently couple them.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict


class QuoteModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    ltp: float
    change: float
    change_pct: float
    volume: int
    realized_vol: float | None = None
    volume_z_score: float | None = None


class BarModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    bar_start: AwareDatetime
    bar_end: AwareDatetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: float | None = None
    is_final: bool = True


class DashboardResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    market_status: str
    quotes: list[QuoteModel]
    seq: int


class StockPageResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    quote: QuoteModel
    bars_1m: list[BarModel]


class WatchlistResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbols: list[str]


class WatchlistUpdateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbols: list[str]


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    feed_status: str
    market_session: str
    source_health: dict[str, str]
