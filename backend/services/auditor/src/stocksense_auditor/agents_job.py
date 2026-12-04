"""Run every analyst agent over the universe for one day and store what each said."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from typing import Any, Final, Protocol

from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    DailySeries,
    MarketView,
    NewsEvent,
    NewsFeed,
    run_analyst,
)
from stocksense_clock import IST
from stocksense_data_access.news_repo import StoredEvent

from stocksense_auditor.beliefs import SymbolHistory

# Long enough for the slowest-fading event to have lost nearly all its weight.
NEWS_LOOKBACK: Final = timedelta(days=60)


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


def market_view(histories: Mapping[str, SymbolHistory]) -> MarketView:
    return MarketView(
        {s: dict(zip(h.dates, h.closes, strict=True)) for s, h in sorted(histories.items())}
    )


def context_for(
    symbol: str,
    as_of: date,
    history: SymbolHistory,
    market: MarketView,
    news: NewsFeed | None = None,
) -> AnalysisContext:
    series = DailySeries(history.dates, history.opens, history.closes, history.volumes)
    return AnalysisContext(symbol, as_of, series, market, news)


def analyse_universe(
    as_of: date, histories: Mapping[str, SymbolHistory], news: NewsFeed | None = None
) -> list[AgentReport]:
    """Every analyst's report on every symbol that has a bar for `as_of`."""
    market = market_view(histories)
    return [
        run_analyst(analyst, context_for(symbol, as_of, history, market, news))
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
