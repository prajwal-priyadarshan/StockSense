import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from stocksense_domain import Bar, Symbol
from stocksense_stream_engine.writers import BarWriter, FeaturesWriter

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_bar_writer_delegates_to_bars_repo() -> None:
    async def run() -> None:
        bars_repo = AsyncMock()
        writer = BarWriter(bars_repo)
        bar = Bar(
            symbol=Symbol("INFY"),
            bar_start=START,
            bar_end=START + timedelta(minutes=1),
            open=1,
            high=2,
            low=0.5,
            close=1.5,
            volume=100,
        )

        await writer.write("1m", bar)

        bars_repo.write_bar.assert_awaited_once_with("1m", bar)

    asyncio.run(run())


class _FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def test_features_writer_writes_to_features_1m_and_1d() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        writer = FeaturesWriter(_FakePool(conn))  # type: ignore[arg-type]

        await writer.write_1m({"symbol": "INFY", "bar_start": START, "log_return": 0.01})
        await writer.write_1d({"symbol": "INFY", "bar_start": START, "log_return": 0.02})

        assert "market.features_1m" in conn.executed[0][0]
        assert "market.features_1d" in conn.executed[1][0]

    asyncio.run(run())
