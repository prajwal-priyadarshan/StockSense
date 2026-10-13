import asyncio
from datetime import UTC, datetime

from stocksense_clock import ReplayClock
from stocksense_data_access import ChunkRow, DocumentRow
from stocksense_news_scout.rss import RssItem
from stocksense_news_scout.scout import ScoutResult, store_items

START = datetime(2026, 10, 13, 9, 0, tzinfo=UTC)


class _FakeDocumentsRepository:
    def __init__(self, existing_hashes: set[str] | None = None) -> None:
        self.documents: list[DocumentRow] = []
        self.chunks: list[ChunkRow] = []
        self._existing_hashes = existing_hashes or set()

    async def insert_document(self, row: DocumentRow) -> bool:
        if row.content_hash in self._existing_hashes:
            return False
        self._existing_hashes.add(row.content_hash)
        self.documents.append(row)
        return True

    async def insert_chunks(self, rows: list[ChunkRow]) -> None:
        self.chunks.extend(rows)


def _clock() -> ReplayClock:
    return ReplayClock(START, holidays=frozenset())


def test_store_items_tags_symbols_chunks_and_embeds_a_new_item() -> None:
    async def run() -> None:
        repo = _FakeDocumentsRepository()
        item = RssItem(
            title="INFY wins a large export order",
            link="https://example.com/1",
            description="Infosys Ltd announced a new multi-year contract today.",
            published_at=START,
            source_name="Example News",
        )

        result = await store_items(
            [item],
            repo=repo,
            source_name="rss",
            known_symbols=["INFY", "TCS"],
            clock=_clock(),
        )

        assert result == ScoutResult(fetched=1, stored=1, duplicates=0)
        assert len(repo.documents) == 1
        assert repo.documents[0].symbols == ("INFY",)
        assert len(repo.chunks) >= 1
        assert all(c.embedding_model == "hashing-v1" for c in repo.chunks)

    asyncio.run(run())


def test_store_items_skips_a_duplicate_without_chunking_it() -> None:
    async def run() -> None:
        item = RssItem(
            title="Repeated headline",
            link="https://example.com/2",
            description="Same body every poll.",
            published_at=START,
            source_name=None,
        )
        # Compute the hash the same way the scout does, to seed the fake repo as "already seen".
        from stocksense_documents import content_hash

        existing = {content_hash(item.title, item.description)}
        repo = _FakeDocumentsRepository(existing_hashes=existing)

        result = await store_items(
            [item], repo=repo, source_name="rss", known_symbols=[], clock=_clock()
        )

        assert result.stored == 0
        assert result.duplicates == 1
        assert repo.documents == []
        assert repo.chunks == []

    asyncio.run(run())


def test_store_items_leaves_symbols_empty_when_nothing_matches() -> None:
    async def run() -> None:
        repo = _FakeDocumentsRepository()
        item = RssItem(
            title="Unrelated monsoon forecast update",
            link="https://example.com/3",
            description="Rainfall is expected to be average this season.",
            published_at=None,
            source_name=None,
        )

        await store_items(
            [item], repo=repo, source_name="rss", known_symbols=["INFY"], clock=_clock()
        )

        assert repo.documents[0].symbols == ()

    asyncio.run(run())
