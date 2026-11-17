import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from stocksense_data_access import BarsRepository
from stocksense_domain import Bar, Symbol

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeConnection:
    def __init__(self, fetch_rows: list[dict[str, object]] | None = None) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []
        self.fetched: list[tuple[str, tuple[object, ...]]] = []
        self._fetch_rows = fetch_rows or []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))

    async def fetch(self, query: str, *params: object) -> list[dict[str, object]]:
        self.fetched.append((query, params))
        return self._fetch_rows


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def _bar(**overrides: object) -> Bar:
    defaults: dict[str, object] = {
        "symbol": Symbol("INFY"),
        "bar_start": START,
        "bar_end": START + timedelta(minutes=1),
        "open": 100.0,
        "high": 101.0,
        "low": 99.0,
        "close": 100.5,
        "volume": 1000,
    }
    defaults.update(overrides)
    return Bar(**defaults)  # type: ignore[arg-type]


def test_write_bar_targets_correct_table_per_interval() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BarsRepository(_FakePool(conn))  # type: ignore[arg-type]

        await repo.write_bar("1m", _bar())

        query, params = conn.executed[0]
        assert "market.bars_1m" in query
        assert params[0] == "INFY"

    asyncio.run(run())


@pytest.mark.parametrize("interval", ["1s", "1m", "1d"])
def test_write_bar_supports_all_intervals(interval: str) -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BarsRepository(_FakePool(conn))  # type: ignore[arg-type]
        await repo.write_bar(interval, _bar())
        query, _ = conn.executed[0]
        assert f"market.bars_{interval}" in query

    asyncio.run(run())


def test_write_bar_rejects_unknown_interval() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BarsRepository(_FakePool(conn))  # type: ignore[arg-type]
        with pytest.raises(KeyError):
            await repo.write_bar("5m", _bar())

    asyncio.run(run())


def test_read_bars_returns_domain_bars() -> None:
    async def run() -> None:
        row = {
            "symbol": "INFY",
            "bar_start": START,
            "bar_end": START + timedelta(minutes=1),
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "volume": 1000,
            "vwap": 100.2,
            "trades": 50,
            "is_final": True,
        }
        conn = _FakeConnection(fetch_rows=[row])
        repo = BarsRepository(_FakePool(conn))  # type: ignore[arg-type]

        bars = await repo.read_bars("1m", Symbol("INFY"), START, START + timedelta(hours=1))

        assert len(bars) == 1
        assert bars[0].symbol.value == "INFY"
        assert bars[0].high == 101.0

    asyncio.run(run())


def test_write_bar_is_idempotent_per_symbol_and_bar_start() -> None:
    connection = _FakeConnection()
    repo = BarsRepository(_FakePool(connection))  # type: ignore[arg-type]

    asyncio.run(repo.write_bar("1d", _bar()))

    query, _ = connection.executed[0]
    assert "ON CONFLICT (symbol, bar_start) DO NOTHING" in query
