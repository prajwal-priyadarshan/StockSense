"""REST API request/response models for the gateway v0 (TRD §7.1, PHASE-02 §6.8).

Deliberately separate from `market_events.py`'s event payloads even though some fields overlap:
the event bus schema (versioned per TRD §6.4) and the `/v1` REST contract evolve independently,
and sharing models would silently couple them.
"""

from __future__ import annotations

from datetime import date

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


class ForecastModel(BaseModel):
    """An open end-of-day forecast. Quantiles are log returns; `price_quantiles` are the same
    levels converted to prices from the issue close, which is what the page shows."""

    model_config = ConfigDict(frozen=True)

    forecast_id: str
    model: str
    horizon: int
    issue_date: date
    maturity_date: date
    issue_close: float
    price_quantiles: dict[str, float]
    scenario_probs: dict[str, float]


class StockPageResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    quote: QuoteModel
    bars_1m: list[BarModel]
    forecasts: list[ForecastModel] = []


class CalibrationWindowModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    horizon: int
    window: int  # trading sessions; a value >= the ledger size means all history
    n: int
    coverage_50: float
    coverage_80: float
    coverage_90: float
    mean_crps: float
    mean_brier: float


class CalibrationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    resolved_forecasts: int
    windows: list[CalibrationWindowModel]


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
