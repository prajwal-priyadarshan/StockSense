"""Unit tests with a fake pool: query shape, tenant scoping and parsing. That the latest row wins
and that tenants cannot see each other is proven against real Postgres in
tests/integration/test_repositories_tenant.py."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from stocksense_data_access import WatchlistRepository
from stocksense_tenancy import Role, TenantContext

USER_ID = uuid.uuid4()
CTX = TenantContext(tenant_id=uuid.uuid4(), user_id=USER_ID, role=Role.OWNER)
NOW = datetime(2026, 9, 23, tzinfo=UTC)


class _FakeConnection:
    def __init__(self, row: dict[str, object] | None = None) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self._row = row

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))

    async def fetchrow(self, query: str, *params: object) -> dict[str, object] | None:
        self.executed.append((query, params))
        return self._row


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def transaction(self):  # noqa: ANN201
        yield self._connection


def test_set_watchlist_sets_the_tenant_then_inserts_a_fact_row() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = WatchlistRepository(_FakePool(conn))  # type: ignore[arg-type]

        await repo.set_watchlist(CTX, USER_ID, ["INFY", "TCS"], known_time=NOW)

        assert "set_config('app.tenant_id'" in conn.executed[0][0]
        assert conn.executed[0][1] == (str(CTX.tenant_id),)
        query, params = conn.executed[1]
        assert "INSERT INTO app.watchlists" in query and "tenant_id" not in query  # from context
        assert '["INFY", "TCS"]' in params

    asyncio.run(run())


def test_current_returns_empty_list_when_never_set() -> None:
    async def run() -> None:
        repo = WatchlistRepository(_FakePool(_FakeConnection(row=None)))  # type: ignore[arg-type]
        assert await repo.current(CTX, USER_ID, NOW) == []

    asyncio.run(run())


def test_current_parses_the_stored_symbols_and_asks_for_the_latest_row() -> None:
    async def run() -> None:
        conn = _FakeConnection(row={"symbols": '["TCS"]'})
        repo = WatchlistRepository(_FakePool(conn))  # type: ignore[arg-type]

        assert await repo.current(CTX, USER_ID, NOW) == ["TCS"]
        query = conn.executed[1][0]
        assert "ORDER BY known_time DESC LIMIT 1" in query and "known_time <= $2" in query

    asyncio.run(run())
