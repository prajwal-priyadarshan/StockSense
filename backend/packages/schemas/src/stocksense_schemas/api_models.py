"""REST API request/response models for the gateway v0 (TRD §7.1, PHASE-02 §6.8).

Deliberately separate from `market_events.py`'s event payloads even though some fields overlap:
the event bus schema (versioned per TRD §6.4) and the `/v1` REST contract evolve independently,
and sharing models would silently couple them.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict


class BeliefSummaryModel(BaseModel):
    """The latest belief for one symbol, at a glance (PHASE-04 §16 2026-10-13: the dev dashboard
    belief panel). Sourced from the Redis hot copy, so `None` means "nothing cached yet", not
    "no belief exists" - a reader that needs the authoritative answer should use
    `BeliefRepository`/`GET /v1/stocks/{symbol}` instead."""

    model_config = ConfigDict(frozen=True)

    horizon: int
    rerate: float
    range: float
    derate: float
    no_edge: bool


class QuoteModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    ltp: float
    change: float
    change_pct: float
    volume: int
    realized_vol: float | None = None
    volume_z_score: float | None = None
    belief: BeliefSummaryModel | None = None
    # "live" when the price is the feed's last trade; "close" when it is the latest daily close
    # (after hours, or with the feed off). `price_as_of` is when that price was set.
    price_source: str = "live"
    price_as_of: datetime | None = None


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


class BeliefModel(BaseModel):
    """The belief for one horizon: scenario probabilities, why it is or is not actionable, and
    the evidence that moved it most (PHASE-04 §6.8)."""

    model_config = ConfigDict(frozen=True)

    horizon: int
    issue_date: date
    probabilities: dict[str, float]
    total_weight: float
    no_edge: bool
    no_edge_reasons: list[str]
    top_evidence: list[tuple[str, float]]
    challenges: list[str] = []  # Skeptic checks that fired, as "check (action)"


class EvidenceModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence_key: str
    source: str
    cluster_id: str
    valid_date: date
    half_life_sessions: float
    # When the evidence became known. The same claim can repeat many times in one session with the
    # same date and cluster (the intraday producer), and this is what tells those rows apart.
    known_time: datetime | None = None
    # Past cases behind this evidence's likelihood ratio at the 5 session horizon. None means too
    # few to use (the ratio is 1, so it carries no information): shown as "n too small".
    n_obs: int | None = None
    label: str = ""  # the key in words


class ScreenerItem(BaseModel):
    """One row of a screener list. `score` is the ranking key; `reasons` explains the rank."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    horizon: int
    score: float
    probabilities: dict[str, float]
    no_edge: bool
    reasons: list[str]
    # How far the belief moved from the horizon's base rate: the largest absolute difference
    # between a scenario's probability and its prior. 0 means "nothing unusual".
    shift: float = 0.0


class ScreenerResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    horizon: int
    rerate: list[ScreenerItem]
    derate: list[ScreenerItem]
    no_edge: int
    # Every symbol with a belief at this horizon, no-edge ones included, largest shift first, so
    # a page built on it is never empty when beliefs exist.
    items: list[ScreenerItem] = []


class DailyCloseModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    close: float


class StockPageResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    quote: QuoteModel
    bars_1m: list[BarModel]
    daily_closes: list[DailyCloseModel] = []  # oldest first, for the price chart
    forecasts: list[ForecastModel] = []
    beliefs: list[BeliefModel] = []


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


class CalibrationComparisonModel(BaseModel):
    """The belief against another model on identical forecasts. `difference` is belief Brier
    minus model Brier: negative means the belief did better."""

    model_config = ConfigDict(frozen=True)

    baseline: str
    horizon: int
    window: int
    n: int
    sessions: int
    belief_brier: float
    baseline_brier: float
    difference: float
    sessions_better: int


class CalibrationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    resolved_forecasts: int
    windows: list[CalibrationWindowModel]
    comparisons: list[CalibrationComparisonModel] = []


class ReliabilityItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    source: str
    horizon: int
    weight: float  # 1.0 trusts the source fully; less means its evidence counts for less
    n_resolved: int  # resolved beliefs the weight was fitted on


class TemperingItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    horizon: int
    tau: float  # how much of the evidence's pull is applied; near 0 means it adds little
    n_resolved: int


class ReliabilityResponse(BaseModel):
    """The newest fitted source reliability and tempering (REMAINING-WORK E-34)."""

    model_config = ConfigDict(frozen=True)

    as_of: date | None
    sources: list[ReliabilityItem]
    tempering: list[TemperingItem]


class TrustPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: date
    source: str
    horizon: int
    weight: float
    n_resolved: int


class ReliabilityBinModel(BaseModel):
    """What the beliefs said a scenario's chance was, against how often it happened."""

    model_config = ConfigDict(frozen=True)

    horizon: int
    scenario: str
    lower: float  # the bin runs from here to 0.1 above
    n: int
    predicted: float
    observed: float


class TrackRecordResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    trust: list[TrustPoint]
    bins: list[ReliabilityBinModel]


class WatchlistResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbols: list[str]


class WatchlistUpdateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbols: list[str]


class MarketRegimeModel(BaseModel):
    """The market's regime as of the latest live daily run."""

    model_config = ConfigDict(frozen=True)

    label: str  # "calm" or "volatile", relative to the history fitted
    probability: float
    as_of: date
    annualised_vol: float


class SourceRefModel(BaseModel):
    """What a piece of agent evidence rests on."""

    model_config = ConfigDict(frozen=True)

    kind: str
    ref_id: str
    value: str
    url: str | None = None


class AgentEvidenceModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence_key: str
    description: str
    direction: int
    strength: str
    half_life_sessions: float
    day: date
    age_sessions: int
    sources: list[SourceRefModel]


class AgentReportModel(BaseModel):
    """One analyst's latest view of one stock."""

    model_config = ConfigDict(frozen=True)

    agent: str
    status: str  # ok, no_data or failed
    stance: str  # positive, neutral or negative
    summary: str
    as_of: date
    scored: bool = True  # false: shown as context, its evidence does not move beliefs yet
    evidence: list[AgentEvidenceModel] = []
    metrics: dict[str, float] = {}
    data_through: date | None = None


class AgentTrustModel(BaseModel):
    """The weight an agent's evidence source has earned at one horizon."""

    model_config = ConfigDict(frozen=True)

    horizon: int
    weight: float
    n_resolved: int


class AgentRosterModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    title: str
    looks_at: str
    scored: bool  # false: its evidence is shown but moves no belief
    trust: list[AgentTrustModel]
    reporting: int  # stocks it gave a view on in its latest reports
    without_view: int  # stocks it had no data for, or failed on


class AgentStanceModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    agent: str
    as_of: date
    status: str
    stance: str


class DisagreementModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    as_of: date
    positive: list[str]
    negative: list[str]


class DataStatusModel(BaseModel):
    """How old the daily data is, and when the daily pipeline last completed."""

    model_config = ConfigDict(frozen=True)

    latest_session: date | None  # newest session with daily bars for the universe
    sessions_behind: int  # whole trading days missing before today
    stale: bool
    last_run_date: date | None = None  # the trading day the last completed run was for
    last_run_finished_at: datetime | None = None


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    feed_status: str
    market_session: str
    source_health: dict[str, str]
    regime: MarketRegimeModel | None = None
    data: DataStatusModel | None = None
