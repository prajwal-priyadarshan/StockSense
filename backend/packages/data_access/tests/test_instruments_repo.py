import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from stocksense_data_access import InstrumentsRepository
from stocksense_domain import Instrument, Symbol

NOW = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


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


def _instrument() -> Instrument:
    return Instrument(
        instrument_token=408065,
        trading_symbol=Symbol("INFY"),
        exchange="NSE",
        segment="NSE",
        lot_size=1,
        tick_size=0.05,
    )


def test_upsert_inserts_a_fact_row() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = InstrumentsRepository(_FakePool(conn))  # type: ignore[arg-type]

        await repo.upsert(_instrument(), known_time=NOW)

        assert len(conn.executed) == 1
        query, params = conn.executed[0]
        assert "market.instruments" in query
        assert "INFY" in params

    asyncio.run(run())


def test_find_by_symbol_returns_none_when_missing() -> None:
    async def run() -> None:
        conn = _FakeConnection(fetch_rows=[])
        repo = InstrumentsRepository(_FakePool(conn))  # type: ignore[arg-type]
        assert await repo.find_by_symbol(Symbol("INFY"), NOW) is None

    asyncio.run(run())


def test_find_by_symbol_returns_latest_known_time_row() -> None:
    async def run() -> None:
        older = {
            "instrument_token": 111,
            "trading_symbol": "INFY",
            "exchange": "NSE",
            "segment": "NSE",
            "lot_size": 1,
            "tick_size": 0.05,
            "isin": None,
            "known_time": datetime(2026, 1, 1, tzinfo=UTC),
        }
        newer = {
            **older,
            "instrument_token": 408065,
            "known_time": datetime(2026, 6, 1, tzinfo=UTC),
        }
        conn = _FakeConnection(fetch_rows=[older, newer])
        repo = InstrumentsRepository(_FakePool(conn))  # type: ignore[arg-type]

        instrument = await repo.find_by_symbol(Symbol("INFY"), NOW)

        assert instrument is not None
        assert instrument.instrument_token == 408065

    asyncio.run(run())
