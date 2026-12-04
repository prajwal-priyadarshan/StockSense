"""The analyst agent contract (MULTI-AGENT-PLATFORM-PLAN §3.2).

An analyst looks at one stock as of one day and returns evidence, never probabilities: the belief
engine turns evidence into numbers from fitted likelihood ratios. Every agent obeys the same rules,
checked for all of them in `tests/agents/test_contract.py`:

- it reads only what was known by the day asked about;
- every piece of evidence names its source;
- the same inputs give the same report;
- missing data is the status `no_data`, and a crash becomes `failed`, so one agent never takes the
  others down.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, Protocol

from stocksense_quant.market_regime import MarketRegime, current_regime

logger = logging.getLogger(__name__)

Status = Literal["ok", "no_data", "failed"]
Stance = Literal["positive", "neutral", "negative"]
# A weighted balance of directions closer to zero than this is no lean either way.
STANCE_THRESHOLD = 0.1


@dataclass(frozen=True)
class DailySeries:
    """One stock's daily bars, oldest first. It may extend past the day being analysed; an agent
    must cut it there (see `up_to`)."""

    dates: tuple[date, ...]
    opens: tuple[float, ...]
    closes: tuple[float, ...]
    volumes: tuple[float, ...]

    def up_to(self, as_of: date) -> DailySeries:
        n = sum(1 for d in self.dates if d <= as_of)
        return DailySeries(self.dates[:n], self.opens[:n], self.closes[:n], self.volumes[:n])


class MarketView:
    """Every stock's closes, for agents that look at the market as a whole. The regime is fitted
    once per day asked about and shared between the stocks analysed in one run."""

    def __init__(self, closes: Mapping[str, Mapping[date, float]]) -> None:
        self.closes = closes
        self._regimes: dict[date, MarketRegime | None] = {}

    def regime(self, as_of: date) -> MarketRegime | None:
        if as_of not in self._regimes:
            self._regimes[as_of] = current_regime(self.closes, as_of)
        return self._regimes[as_of]

    def sessions(self, as_of: date) -> list[date]:
        return sorted({d for by_date in self.closes.values() for d in by_date if d <= as_of})


@dataclass(frozen=True)
class NewsEvent:
    """A company event read out of one document, with the words it was read from."""

    event_id: str
    document_id: str
    symbol: str
    event_type: str
    direction: str
    severity: str
    claim: str
    quotes: tuple[str, ...]
    published_at: datetime
    story_id: str  # shared by documents that tell the same story
    source_name: str
    url: str | None = None


@dataclass(frozen=True)
class NewsFeed:
    """The events known, and the last day the feeds were successfully read: without that, finding
    nothing would say nothing."""

    events: tuple[NewsEvent, ...]
    collected_through: date | None


@dataclass(frozen=True)
class FinancialResult:
    """One quarter's headline figures as published on `published`, in rupees crore."""

    symbol: str
    period_end: date
    basis: str  # consolidated or standalone
    published: date  # when the market could first know it, never the quarter's end
    revenue: float | None
    net_profit: float | None
    operating_profit: float | None
    eps: float | None
    source: str
    url: str | None = None


@dataclass(frozen=True)
class Deal:
    """One side of a bulk or block deal, as the exchange lists it."""

    symbol: str
    trade_date: date
    kind: str  # bulk or block
    client: str
    side: str  # buy or sell
    quantity: float
    price: float


@dataclass(frozen=True)
class InstitutionalFlow:
    trade_date: date
    category: str  # fii or dii
    net_value: float  # rupees crore; positive is buying


@dataclass(frozen=True)
class FlowData:
    """Deals and institutional figures, and the stretch of days the imported deal files cover:
    without that, finding no deals would say nothing."""

    deals: tuple[Deal, ...]
    institutional: tuple[InstitutionalFlow, ...]
    covered_through: date | None
    covered_from: date | None = None


@dataclass(frozen=True)
class AnalysisContext:
    symbol: str
    as_of: date
    series: DailySeries
    market: MarketView
    news: NewsFeed | None = None
    results: tuple[FinancialResult, ...] = ()
    flows: FlowData | None = None


@dataclass(frozen=True)
class SourceRef:
    kind: Literal["bar", "market", "document", "result", "deal"]
    ref_id: str
    value: str  # the quote or the numbers this rests on, in words
    url: str | None = None


@dataclass(frozen=True)
class EvidenceItem:
    evidence_key: str  # "<type>:<strength>", what likelihood ratios are keyed by
    description: str  # the same thing in plain words
    direction: int  # +1 leans up, -1 leans down, 0 says nothing about direction
    strength: Literal["weak", "strong"]
    half_life_sessions: float
    day: date
    age_sessions: int
    sources: tuple[SourceRef, ...]


@dataclass(frozen=True)
class AgentReport:
    agent: str
    symbol: str
    as_of: date
    status: Status
    stance: Stance
    summary: str
    evidence: tuple[EvidenceItem, ...] = ()
    metrics: Mapping[str, float] = field(default_factory=dict)
    data_through: date | None = None


class Analyst(Protocol):
    name: str
    source: str  # the evidence source whose track record this agent's weight follows
    title: str  # for people
    looks_at: str
    scored: bool  # whether its evidence has fitted likelihood ratios and so moves beliefs

    def analyse(self, context: AnalysisContext) -> AgentReport: ...


def stance_of(evidence: Sequence[EvidenceItem]) -> Stance:
    """The direction the evidence leans, newer evidence counting for more."""
    balance = sum(e.direction * 0.5 ** (e.age_sessions / e.half_life_sessions) for e in evidence)
    if balance > STANCE_THRESHOLD:
        return "positive"
    if balance < -STANCE_THRESHOLD:
        return "negative"
    return "neutral"


def no_data(analyst: str, context: AnalysisContext, reason: str) -> AgentReport:
    return AgentReport(analyst, context.symbol, context.as_of, "no_data", "neutral", reason)


def run_analyst(analyst: Analyst, context: AnalysisContext) -> AgentReport:
    """Run one agent. A failure is reported as that agent's status; it never stops the others."""
    try:
        return analyst.analyse(context)
    except Exception as error:  # noqa: BLE001 - the contract: failure is a status, not a crash
        logger.exception("analyst_failed", extra={"agent": analyst.name, "symbol": context.symbol})
        return AgentReport(
            analyst.name,
            context.symbol,
            context.as_of,
            "failed",
            "neutral",
            f"the agent failed: {type(error).__name__}: {error}",
        )
