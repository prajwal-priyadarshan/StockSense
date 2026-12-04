import asyncio
from datetime import UTC, date, datetime, timedelta

from stocksense_auditor.agents_job import Inputs, analyse_universe, news_feed
from stocksense_auditor.beliefs import build_history
from stocksense_data_access.news_repo import StoredEvent

DAYS = tuple(date(2026, 11, 2) + timedelta(days=i) for i in range(33))


class _Bar:
    def __init__(self, day: date) -> None:
        self.bar_start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        self.open = self.close = 100.0
        self.volume = 1000.0


LATE = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)  # already 5 December in India


class _News:
    def __init__(self, *events: StoredEvent) -> None:
        self.events = list(events)
        self.since: datetime | None = None

    async def events_published_since(self, since: datetime, symbol: str | None = None):  # type: ignore[no-untyped-def]
        self.since = since
        return self.events

    async def collected_through(self) -> datetime | None:
        return LATE


EVENT = StoredEvent(
    event_id="e",
    document_id="d",
    symbol="INFY",
    event_type="order_win",
    direction="positive",
    severity="strong",
    claim="Infosys won an order",
    quotes=("won an order",),
    published_at=datetime(2026, 12, 4, 6, 0, tzinfo=UTC),
    story_id="d",
    source_name="exchange",
    url=None,
)


def test_the_feed_is_loaded_for_the_weeks_before_the_day_and_dated_in_indian_time() -> None:
    repo = _News(EVENT)
    feed = asyncio.run(news_feed(repo, DAYS[-1]))
    assert feed.collected_through == date(2026, 12, 5)
    assert [e.event_id for e in feed.events] == ["e"]
    assert repo.since is not None and repo.since.date() < DAYS[-1] - timedelta(days=40)


def test_the_daily_run_gives_the_news_agent_what_was_collected() -> None:
    history = build_history("INFY", [_Bar(d) for d in DAYS])
    feed = asyncio.run(news_feed(_News(EVENT), DAYS[-1]))
    reports = analyse_universe(DAYS[-1], {"INFY": history}, Inputs(news=feed))
    news = next(r for r in reports if r.agent == "news")
    assert news.status == "ok" and len(news.evidence) == 1
