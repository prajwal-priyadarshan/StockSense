"""Run every analyst agent over the universe for one day and store what each said."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Final, Protocol

from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    DailySeries,
    Deal,
    FinancialResult,
    FlowData,
    InstitutionalFlow,
    MarketView,
    NewsEvent,
    NewsFeed,
    run_analyst,
)
from stocksense_clock import IST
from stocksense_data_access.financials_repo import FinancialsRepository, StoredResult
from stocksense_data_access.flows_repo import FlowsRepository, StoredDeal, StoredInstitutional
from stocksense_data_access.news_repo import NewsRepository, StoredEvent
from stocksense_data_access.postgres import PostgresPool

from stocksense_auditor.beliefs import SymbolHistory

# Long enough for the slowest-fading event to have lost nearly all its weight.
NEWS_LOOKBACK: Final = timedelta(days=60)
# Two years of quarters and some room, so a quarter and the one a year before are both there.
RESULTS_LOOKBACK: Final = timedelta(days=800)
FLOW_LOOKBACK: Final = timedelta(days=60)


class NewsEvents(Protocol):
    async def events_published_since(
        self, since: datetime, symbol: str | None = None
    ) -> list[StoredEvent]: ...

    async def collected_through(self) -> datetime | None: ...


async def news_feed(repo: NewsEvents, as_of: date, symbol: str | None = None) -> NewsFeed:
    """What the news agent may look at for `as_of`; the agent itself ignores anything later."""
    since = datetime.combine(as_of - NEWS_LOOKBACK, time.min, tzinfo=IST)
    stored = await repo.events_published_since(since, symbol)
    collected = await repo.collected_through()
    return NewsFeed(
        tuple(
            NewsEvent(
                event_id=e.event_id,
                document_id=e.document_id,
                symbol=e.symbol,
                event_type=e.event_type,
                direction=e.direction,
                severity=e.severity,
                claim=e.claim,
                quotes=e.quotes,
                published_at=e.published_at,
                story_id=e.story_id,
                source_name=e.source_name,
                url=e.url,
            )
            for e in stored
        ),
        collected.astimezone(IST).date() if collected else None,
    )


class Results(Protocol):
    async def published_between(
        self, first: date, last: date, symbol: str | None = None
    ) -> list[StoredResult]: ...


class Flows(Protocol):
    async def coverage(self, as_of: date) -> tuple[date, date] | None: ...

    async def deals_between(
        self, first: date, last: date, symbol: str | None = None
    ) -> list[StoredDeal]: ...

    async def institutional_between(self, first: date, last: date) -> list[StoredInstitutional]: ...


async def financial_results(
    repo: Results, as_of: date, symbol: str | None = None
) -> tuple[FinancialResult, ...]:
    stored = await repo.published_between(as_of - RESULTS_LOOKBACK, as_of, symbol)
    return tuple(FinancialResult(**asdict(r)) for r in stored)


async def flow_data(repo: Flows, as_of: date, symbol: str | None = None) -> FlowData:
    since = as_of - FLOW_LOOKBACK
    covered = await repo.coverage(as_of)
    deals = await repo.deals_between(since, as_of, symbol)
    figures = await repo.institutional_between(since, as_of)
    return FlowData(
        tuple(Deal(**asdict(d)) for d in deals),
        tuple(InstitutionalFlow(**asdict(f)) for f in figures),
        covered[1] if covered else None,
        covered[0] if covered else None,
    )


@dataclass(frozen=True)
class Inputs:
    """What the agents may read beyond prices: news, filed results and large trades."""

    news: NewsFeed | None = None
    results: tuple[FinancialResult, ...] = ()
    flows: FlowData | None = None


NOTHING_ELSE: Final = Inputs()


async def load_inputs(pool: PostgresPool, as_of: date, symbol: str | None = None) -> Inputs:
    return Inputs(
        await news_feed(NewsRepository(pool), as_of, symbol),
        await financial_results(FinancialsRepository(pool), as_of, symbol),
        await flow_data(FlowsRepository(pool), as_of, symbol),
    )


def market_view(histories: Mapping[str, SymbolHistory]) -> MarketView:
    return MarketView(
        {s: dict(zip(h.dates, h.closes, strict=True)) for s, h in sorted(histories.items())}
    )


def context_for(
    symbol: str,
    as_of: date,
    history: SymbolHistory,
    market: MarketView,
    inputs: Inputs = NOTHING_ELSE,
) -> AnalysisContext:
    series = DailySeries(history.dates, history.opens, history.closes, history.volumes)
    return AnalysisContext(symbol, as_of, series, market, inputs.news, inputs.results, inputs.flows)


def analyse_universe(
    as_of: date, histories: Mapping[str, SymbolHistory], inputs: Inputs = NOTHING_ELSE
) -> list[AgentReport]:
    """Every analyst's report on every symbol that has a bar for `as_of`."""
    market = market_view(histories)
    return [
        run_analyst(analyst, context_for(symbol, as_of, history, market, inputs))
        for symbol, history in sorted(histories.items())
        if history.index_of(as_of) is not None
        for analyst in ANALYSTS
    ]


def report_row(report: AgentReport, known_time: datetime) -> dict[str, Any]:
    """The report as plain data. Its identity is its content, so rerunning an unchanged analysis
    stores nothing new."""
    evidence = json.loads(json.dumps([asdict(item) for item in report.evidence], default=str))
    row: dict[str, Any] = {
        "symbol": report.symbol,
        "agent": report.agent,
        "as_of": report.as_of,
        "status": report.status,
        "stance": report.stance,
        "summary": report.summary,
        "evidence": evidence,
        "metrics": dict(report.metrics),
        "data_through": report.data_through,
    }
    row["report_id"] = hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()[:32]
    row["known_time"] = known_time
    return row
