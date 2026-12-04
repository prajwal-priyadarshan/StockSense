from datetime import UTC, date, datetime, timedelta

from stocksense_agents.analysts.news import NewsAnalyst
from stocksense_agents.base import (
    AnalysisContext,
    DailySeries,
    MarketView,
    NewsEvent,
    NewsFeed,
)

DAYS = tuple(date(2026, 11, 2) + timedelta(days=i) for i in range(33))
TODAY = DAYS[-1]


def _event(name: str, day: date, **changes: object) -> NewsEvent:
    values: dict[str, object] = {
        "event_id": name,
        "document_id": f"doc-{name}",
        "symbol": "INFY",
        "event_type": "order_win",
        "direction": "positive",
        "severity": "strong",
        "claim": "Infosys won a large order",
        "quotes": ("won a large order",),
        "published_at": datetime(day.year, day.month, day.day, 6, 0, tzinfo=UTC),
        "story_id": f"story-{name}",
        "source_name": "exchange",
        "url": f"https://example.com/{name}.pdf",
    }
    values.update(changes)
    return NewsEvent(**values)  # type: ignore[arg-type]


def _context(*events: NewsEvent, collected: date | None = TODAY) -> AnalysisContext:
    series = DailySeries(DAYS, (1.0,) * 33, (1.0,) * 33, (1.0,) * 33)
    market = MarketView({"INFY": dict.fromkeys(DAYS, 1.0)})
    return AnalysisContext("INFY", TODAY, series, market, NewsFeed(events, collected))


def test_an_announcement_made_today_appears_with_its_quote_and_link() -> None:
    report = NewsAnalyst().analyse(_context(_event("a", TODAY)))
    (item,) = report.evidence
    assert report.status == "ok" and report.stance == "positive"
    assert item.evidence_key == "event.order_win.positive:strong"
    assert item.description == "Order win: Infosys won a large order"
    (source,) = item.sources
    assert (source.kind, source.value) == ("document", "won a large order")
    assert source.url == "https://example.com/a.pdf"


def test_one_story_told_twice_is_one_piece_of_evidence_with_both_sources() -> None:
    twice = (
        _event("a", TODAY, story_id="s", source_name="paper"),
        _event("b", TODAY, story_id="s", source_name="wire"),
    )
    (item,) = NewsAnalyst().analyse(_context(*twice)).evidence
    assert [s.ref_id for s in item.sources] == ["doc-a", "doc-b"]


def test_old_events_fade_out_and_events_after_the_day_are_not_seen() -> None:
    report = NewsAnalyst().analyse(
        _context(_event("old", DAYS[0], event_type="other"), _event("next", TODAY + timedelta(1)))
    )
    assert report.status == "ok" and report.evidence == () and report.stance == "neutral"
    assert "No company events" in report.summary


def test_events_about_another_company_are_ignored() -> None:
    report = NewsAnalyst().analyse(_context(_event("a", TODAY, symbol="TCS")))
    assert report.evidence == ()


def test_silence_is_only_reported_when_the_feeds_were_actually_read() -> None:
    assert NewsAnalyst().analyse(_context(collected=None)).status == "no_data"
    stale = NewsAnalyst().analyse(_context(collected=TODAY - timedelta(days=9)))
    assert stale.status == "no_data" and "last read" in stale.summary


def test_the_agent_is_context_until_its_events_have_been_scored() -> None:
    assert NewsAnalyst().scored is False
