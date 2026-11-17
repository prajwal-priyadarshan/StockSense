import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from stocksense_data_access.bitemporal import BitemporalRepository, as_of_clause


def test_as_of_clause_builds_expected_fragment() -> None:
    assert as_of_clause("known_time", 1) == "known_time <= $1"
    assert as_of_clause("known_time", 3) == "known_time <= $3"


class _FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self.fetched: list[tuple[str, tuple[object, ...]]] = []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))

    async def fetch(self, query: str, *params: object) -> list[dict[str, object]]:
        self.fetched.append((query, params))
        return [{"ok": True}]


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def test_insert_fact_builds_expected_insert_statement() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.evidence")  # type: ignore[arg-type]

        await repo.insert_fact({"symbol": "INFY", "known_time": datetime(2026, 9, 23, tzinfo=UTC)})

        assert len(conn.executed) == 1
        query, params = conn.executed[0]
        assert query == "INSERT INTO ledger.evidence (symbol, known_time) VALUES ($1, $2)"
        assert params == ("INFY", datetime(2026, 9, 23, tzinfo=UTC))

    asyncio.run(run())


def test_insert_fact_appends_on_conflict_clause() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.events")  # type: ignore[arg-type]

        await repo.insert_fact(
            {"event_id": "e1", "known_time": datetime(2026, 9, 23, tzinfo=UTC)},
            on_conflict="ON CONFLICT (event_id, known_time) DO NOTHING",
        )

        query, _params = conn.executed[0]
        assert query == (
            "INSERT INTO ledger.events (event_id, known_time) VALUES ($1, $2) "
            "ON CONFLICT (event_id, known_time) DO NOTHING"
        )

    asyncio.run(run())


def test_select_as_of_binds_as_of_after_extra_params() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.evidence")  # type: ignore[arg-type]
        as_of = datetime(2026, 9, 23, tzinfo=UTC)

        await repo.select_as_of(as_of, extra_where="symbol = $1", extra_params=("INFY",))

        query, params = conn.fetched[0]
        assert query == "SELECT * FROM ledger.evidence WHERE known_time <= $2 AND symbol = $1"
        assert params == ("INFY", as_of)

    asyncio.run(run())


def test_select_as_of_with_no_extra_where() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.evidence")  # type: ignore[arg-type]
        as_of = datetime(2026, 9, 23, tzinfo=UTC)

        await repo.select_as_of(as_of)

        query, params = conn.fetched[0]
        assert query == "SELECT * FROM ledger.evidence WHERE known_time <= $1"
        assert params == (as_of,)

    asyncio.run(run())
