import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from stocksense_data_access import WatchlistRepository

USER_ID = uuid.uuid4()
NOW = datetime(2026, 9, 23, tzinfo=UTC)


class _FakeConnection:
    def __init__(self, fetch_rows: list[dict[str, object]] | None = None) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self._fetch_rows = fetch_rows or []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))

    async def fetch(self, query: str, *params: object) -> list[dict[str, object]]:
        return self._fetch_rows


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def test_set_watchlist_inserts_a_fact_row() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = WatchlistRepository(_FakePool(conn))  # type: ignore[arg-type]

        await repo.set_watchlist(USER_ID, ["INFY", "TCS"], known_time=NOW)

        query, params = conn.executed[0]
        assert "app.watchlists" in query
        assert '["INFY", "TCS"]' in params

    asyncio.run(run())


def test_current_returns_empty_list_when_never_set() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetch_rows=[])
        repo = WatchlistRepository(_FakePool(conn))  # type: ignore[arg-type]
        assert await repo.current(USER_ID, NOW) == []

    asyncio.run(run())


def test_current_returns_latest_known_time_row() -> None:
    async def run() -> None:
        older = {
            "user_id": USER_ID,
            "symbols": '["INFY"]',
            "known_time": datetime(2026, 1, 1, tzinfo=UTC),
        }
        newer = {
            "user_id": USER_ID,
            "symbols": '["TCS"]',
            "known_time": datetime(2026, 6, 1, tzinfo=UTC),
        }
        conn = _FakeConnection(fetch_rows=[older, newer])
        repo = WatchlistRepository(_FakePool(conn))  # type: ignore[arg-type]

        symbols = await repo.current(USER_ID, NOW)

        assert symbols == ["TCS"]

    asyncio.run(run())
