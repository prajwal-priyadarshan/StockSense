"""The contract every analyst agent obeys (MULTI-AGENT-PLATFORM-PLAN §3.2).

Each test runs against every registered agent, so a new agent is checked the moment it is added.
"""

from __future__ import annotations

import math
import random
from datetime import UTC, date, datetime, timedelta

import pytest
from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.base import (
    AnalysisContext,
    Analyst,
    DailySeries,
    MarketView,
    NewsEvent,
    NewsFeed,
    run_analyst,
)

SESSIONS = 260


def _series(seed: int, n: int = SESSIONS, wild_from: int | None = None) -> DailySeries:
    """A synthetic stock with a quiet stretch, a volatile one and enough moves to raise signals.
    `wild_from` rewrites every later session, to prove the past does not depend on the future."""
    rng = random.Random(seed)
    price = 100.0
    days, opens, closes, volumes = [], [], [], []
    for i in range(n):
        vol = 0.025 if 150 <= i < 200 or i >= 240 else 0.008
        price *= math.exp(rng.gauss(0.0005, vol))
        close = price
        if wild_from is not None and i >= wild_from:
            close = price * (1.2 if i % 2 else 0.85)
        days.append(date(2025, 1, 1) + timedelta(days=i))
        opens.append(close * (1 + rng.gauss(0, 0.012)))
        closes.append(close)
        volumes.append(1000.0 * (3 if rng.random() < 0.08 else 1) + rng.random() * 100)
    return DailySeries(tuple(days), tuple(opens), tuple(closes), tuple(volumes))


def _context(at: int, wild_from: int | None = None) -> AnalysisContext:
    universe = {f"S{i}": _series(i, wild_from=wild_from) for i in range(12)}
    series = universe["S0"]
    market = MarketView({s: dict(zip(v.dates, v.closes, strict=True)) for s, v in universe.items()})
    as_of = series.dates[at]
    news = None if at < 60 else _news(series, wild_from=wild_from)
    return AnalysisContext("S0", as_of, series, market, news)


def _news(series: DailySeries, wild_from: int | None) -> NewsFeed:
    """One announcement every fourth session; `wild_from` adds contrary ones after that point."""
    events = [_event(i, series.dates[i], "positive") for i in range(60, len(series.dates), 4)]
    if wild_from is not None:
        events += [
            _event(1000 + i, series.dates[i], "negative") for i in range(wild_from, SESSIONS)
        ]
    return NewsFeed(tuple(events), collected_through=series.dates[-1])


def _event(n: int, day: date, direction: str) -> NewsEvent:
    return NewsEvent(
        event_id=f"e{n}",
        document_id=f"d{n}",
        symbol="S0",
        event_type="order_win",
        direction=direction,
        severity="weak",
        claim="The company won an order",
        quotes=("has won an order",),
        published_at=datetime(day.year, day.month, day.day, 6, 0, tzinfo=UTC),
        story_id=f"d{n}",
        source_name="exchange",
        url="https://example.com/a.pdf",
    )


def test_the_agents_have_distinct_names() -> None:
    assert [a.name for a in ANALYSTS] == ["technical", "quant", "regime", "news"]


@pytest.mark.parametrize("analyst", ANALYSTS, ids=lambda a: a.name)
def test_a_report_never_depends_on_later_bars(analyst: Analyst) -> None:
    for at in (170, 205, 243):
        assert analyst.analyse(_context(at)) == analyst.analyse(_context(at, wild_from=at + 1))


@pytest.mark.parametrize("analyst", ANALYSTS, ids=lambda a: a.name)
def test_the_same_inputs_give_the_same_report(analyst: Analyst) -> None:
    assert analyst.analyse(_context(243)) == analyst.analyse(_context(243))


@pytest.mark.parametrize("analyst", ANALYSTS, ids=lambda a: a.name)
def test_every_piece_of_evidence_names_its_source_and_reads_in_words(analyst: Analyst) -> None:
    seen = 0
    for at in range(150, SESSIONS):
        report = analyst.analyse(_context(at))
        assert report.status == "ok" and report.agent == analyst.name and report.summary
        assert report.stance in {"positive", "neutral", "negative"}
        for item in report.evidence:
            seen += 1
            assert item.sources and all(s.ref_id and s.value for s in item.sources)
            assert item.description and "." not in item.description.split(" ")[0]
            assert item.day <= report.as_of
    assert seen > 0, "the synthetic history must exercise this agent"


@pytest.mark.parametrize("analyst", ANALYSTS, ids=lambda a: a.name)
def test_too_little_history_is_reported_not_guessed(analyst: Analyst) -> None:
    report = analyst.analyse(_context(40))
    assert report.status == "no_data" and report.evidence == () and report.stance == "neutral"


def test_an_agent_that_breaks_becomes_a_failed_report_not_a_crash() -> None:
    class Broken:
        name = "broken"
        source = "technical"

        def analyse(self, context: AnalysisContext) -> object:
            raise ZeroDivisionError("bad input")

    report = run_analyst(Broken(), _context(200))  # type: ignore[arg-type]
    assert report.status == "failed" and "ZeroDivisionError" in report.summary
    assert report.evidence == ()
