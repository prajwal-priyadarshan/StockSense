import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from stocksense_data_access import ChunkRow, DocumentRow, DocumentsRepository

NOW = datetime(2026, 10, 13, 9, 0, tzinfo=UTC)


class _FakeConnection:
    def __init__(
        self,
        fetchrow_result: dict[str, object] | None = None,
        fetch_rows: list[dict[str, object]] | None = None,
    ) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self.executemany_calls: list[tuple[str, list[tuple[object, ...]]]] = []
        self.fetchrow_calls: list[tuple[str, tuple[object, ...]]] = []
        self.fetch_calls: list[tuple[str, tuple[object, ...]]] = []
        self._fetchrow_result = fetchrow_result
        self._fetch_rows = fetch_rows or []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))

    async def executemany(self, query: str, rows: list[tuple[object, ...]]) -> None:
        self.executemany_calls.append((query, rows))

    async def fetchrow(self, query: str, *params: object) -> dict[str, object] | None:
        self.fetchrow_calls.append((query, params))
        return self._fetchrow_result

    async def fetch(self, query: str, *params: object) -> list[dict[str, object]]:
        self.fetch_calls.append((query, params))
        return self._fetch_rows


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def _document(**overrides: object) -> DocumentRow:
    defaults: dict[str, object] = {
        "document_id": "doc-1",
        "source": "news",
        "source_name": "google_news_rss",
        "content_hash": "hash-1",
        "title": "Infosys wins order",
        "raw_text": "Infosys Ltd announced a new order.",
        "fetched_at": NOW,
        "symbols": ("INFY",),
        "published_at": NOW,
    }
    defaults.update(overrides)
    return DocumentRow(**defaults)  # type: ignore[arg-type]


def test_insert_document_returns_true_when_a_new_row_is_inserted() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetchrow_result={"document_id": "doc-1"})
        repo = DocumentsRepository(_FakePool(conn))

        inserted = await repo.insert_document(_document())

        assert inserted is True
        assert conn.fetchrow_calls[0][1][0] == "doc-1"

    asyncio.run(run())


def test_insert_document_returns_false_on_a_dedup_conflict() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetchrow_result=None)
        repo = DocumentsRepository(_FakePool(conn))

        inserted = await repo.insert_document(_document())

        assert inserted is False

    asyncio.run(run())


def test_insert_chunks_formats_the_embedding_as_a_pgvector_literal() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = DocumentsRepository(_FakePool(conn))
        chunk = ChunkRow(
            chunk_id="doc-1-0",
            document_id="doc-1",
            chunk_index=0,
            chunk_text="Infosys Ltd announced a new order.",
            embedding_model="hashing-v1",
            embedding=[0.5, -0.25, 1.0],
        )

        await repo.insert_chunks([chunk])

        query, rows = conn.executemany_calls[0]
        assert "::vector" in query
        assert rows[0][-1] == "[0.5,-0.25,1.0]"

    asyncio.run(run())


def test_insert_chunks_is_a_no_op_for_an_empty_list() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = DocumentsRepository(_FakePool(conn))

        await repo.insert_chunks([])

        assert conn.executemany_calls == []

    asyncio.run(run())


def test_similar_chunks_parses_rows_into_similarchunk() -> None:
    async def run() -> None:
        conn = _FakeConnection(
            fetch_rows=[
                {
                    "chunk_id": "doc-1-0",
                    "document_id": "doc-1",
                    "chunk_text": "text",
                    "distance": 0.1,
                    "title": "Infosys wins order",
                    "url": "https://example.com",
                    "symbols": ["INFY"],
                }
            ]
        )
        repo = DocumentsRepository(_FakePool(conn))

        results = await repo.similar_chunks([0.1] * 3, embedding_model="hashing-v1", limit=5)

        assert len(results) == 1
        assert results[0].chunk_id == "doc-1-0"
        assert results[0].symbols == ("INFY",)
        query, params = conn.fetch_calls[0]
        assert "c.embedding_model = $2" in query
        assert params[1] == "hashing-v1"

    asyncio.run(run())


def test_similar_chunks_filters_by_symbol_when_given() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetch_rows=[])
        repo = DocumentsRepository(_FakePool(conn))

        await repo.similar_chunks([0.1] * 3, embedding_model="hashing-v1", symbol="INFY")

        query, params = conn.fetch_calls[0]
        assert "$3 = ANY(d.symbols)" in query
        assert params[2] == "INFY"

    asyncio.run(run())


def test_document_exists_true_when_a_row_is_found() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetchrow_result={"1": 1})
        repo = DocumentsRepository(_FakePool(conn))

        assert await repo.document_exists("google_news_rss", "hash-1") is True

    asyncio.run(run())


def test_document_exists_false_when_no_row_is_found() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetchrow_result=None)
        repo = DocumentsRepository(_FakePool(conn))

        assert await repo.document_exists("google_news_rss", "hash-1") is False

    asyncio.run(run())
