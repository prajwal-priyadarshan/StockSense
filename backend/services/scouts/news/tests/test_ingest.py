import asyncio
from datetime import UTC, datetime, timedelta

from stocksense_clock import ReplayClock
from stocksense_data_access import ChunkRow, DocumentRow
from stocksense_data_access.news_repo import FeedHealth, StoryDocument
from stocksense_documents.companies import CompanyNames
from stocksense_documents.embedding import embed
from stocksense_news_scout.ingest import cluster_recent, ingest_feeds
from stocksense_news_scout.sources import FeedSource

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
NAMES = CompanyNames({"INFY": ("Infosys Limited",), "TCS": ("Tata Consultancy Services Limited",)})
FILINGS = FeedSource("exchange", "filings", "https://example.com/filings.xml")
NEWS = FeedSource("paper", "news", "https://example.com/news.xml")


def _feed(*items: tuple[str, str, str]) -> str:
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link><description>{d}</description>"
        "<pubDate>04-Dec-2026 14:35:21</pubDate></item>"
        for t, link, d in items
    )
    return f"<rss version='2.0'><channel>{body}</channel></rss>"


class _Documents:
    def __init__(self) -> None:
        self.documents: list[DocumentRow] = []

    async def insert_document(self, row: DocumentRow) -> bool:
        if any(
            (d.source_name, d.content_hash) == (row.source_name, row.content_hash)
            for d in self.documents
        ):
            return False
        self.documents.append(row)
        return True

    async def insert_chunks(self, rows: list[ChunkRow]) -> None: ...


class _Feeds:
    def __init__(self) -> None:
        self.payloads: list[tuple[str, str]] = []
        self.states: dict[str, FeedHealth] = {}

    async def health(self, name: str) -> FeedHealth | None:
        return self.states.get(name)

    async def save_payload(self, name: str, body: str, fetched_at: datetime) -> None:
        self.payloads.append((name, body))

    async def save_health(self, health: FeedHealth) -> None:
        self.states[health.source_name] = health


def _run(feeds, pages, documents, state, at=NOW):  # type: ignore[no-untyped-def]
    async def fetch(url: str) -> str:
        page = pages[url]
        if isinstance(page, Exception):
            raise page
        return page

    return asyncio.run(
        ingest_feeds(
            feeds,
            fetch=fetch,
            documents=documents,
            feeds=state,
            names=NAMES,
            clock=ReplayClock(at, holidays=frozenset()),
        )
    )


def test_only_filings_by_companies_in_the_universe_are_kept_after_the_raw_feed_is_saved() -> None:
    documents, state = _Documents(), _Feeds()
    page = _feed(
        ("Infosys Limited", "https://example.com/1.pdf", "Infosys has informed the Exchange."),
        ("Infosys BPM Limited", "https://example.com/2.pdf", "A subsidiary mentions TCS."),
    )
    (result,) = _run([FILINGS], {FILINGS.url: page}, documents, state)
    assert (result.status, result.fetched, result.stored, result.unrelated) == ("ok", 2, 1, 1)
    (kept,) = documents.documents
    assert (kept.source, kept.symbols) == ("filings", ("INFY",))
    assert state.payloads == [("exchange", page)]
    assert state.states["exchange"].last_success_at == NOW


def test_two_filings_with_the_same_wording_are_both_kept_and_a_refetch_adds_nothing() -> None:
    documents, state = _Documents(), _Feeds()
    page = _feed(
        ("Infosys Limited", "https://example.com/1.pdf", "Infosys has informed the Exchange."),
        ("Infosys Limited", "https://example.com/2.pdf", "Infosys has informed the Exchange."),
    )
    (first,) = _run([FILINGS], {FILINGS.url: page}, documents, state)
    (second,) = _run([FILINGS], {FILINGS.url: page}, documents, state)
    assert (first.stored, second.stored, second.duplicates) == (2, 0, 2)


def test_news_is_tagged_by_company_name_as_well_as_ticker() -> None:
    documents = _Documents()
    page = _feed(("Infosys and TCS shares rise", "https://example.com/n", "Both gained."))
    _run([NEWS], {NEWS.url: page}, documents, _Feeds())
    assert documents.documents[0].symbols == ("INFY", "TCS")
    assert documents.documents[0].source == "news"


def test_a_failing_feed_is_reported_backed_off_and_does_not_stop_the_others() -> None:
    documents, state = _Documents(), _Feeds()
    pages = {
        FILINGS.url: TimeoutError("no answer"),
        NEWS.url: _feed(("TCS update", "https://example.com/n", "TCS said so.")),
    }
    failed, fine = _run([FILINGS, NEWS], pages, documents, state)
    assert (failed.status, fine.status, fine.stored) == ("failed", "ok", 1)
    assert "TimeoutError" in (failed.error or "")
    health = state.states["exchange"]
    assert health.consecutive_failures == 1 and health.last_success_at is None

    (waiting,) = _run([FILINGS], pages, documents, state, at=NOW + timedelta(minutes=1))
    assert waiting.status == "waiting"
    (again,) = _run([FILINGS], pages, documents, state, at=NOW + timedelta(minutes=6))
    assert again.status == "failed" and state.states["exchange"].consecutive_failures == 2


def test_a_page_that_is_not_a_feed_counts_as_a_failure() -> None:
    state = _Feeds()
    (result,) = _run([NEWS], {NEWS.url: "<html>blocked"}, _Documents(), state)
    assert result.status == "failed"
    assert state.states["paper"].consecutive_failures == 1


class _Stories:
    def __init__(self, documents: list[StoryDocument]) -> None:
        self.documents = documents
        self.assigned: dict[str, str] = {}

    async def story_documents(self, since: datetime) -> list[StoryDocument]:
        return self.documents

    async def assign_stories(self, assignment: dict[str, str]) -> None:
        self.assigned.update(assignment)


def _story(doc: str, source: str, text: str, cluster: str | None = None) -> StoryDocument:
    return StoryDocument(doc, source, NOW, text, ("INFY",), cluster)


def test_a_repeat_of_a_story_joins_the_cluster_it_already_has() -> None:
    text = "Infosys wins a large multi year digital order from a European bank"
    repo = _Stories([_story("a", "paper", text, "story-1"), _story("b", "wire", text)])
    asyncio.run(cluster_recent(repo, since=NOW - timedelta(days=3), embed=embed))
    assert repo.assigned == {"b": "story-1"}
