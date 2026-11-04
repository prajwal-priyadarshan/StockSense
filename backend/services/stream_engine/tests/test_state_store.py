import asyncio
from datetime import UTC, datetime, timedelta

from stocksense_domain import Bar, Symbol
from stocksense_stream_engine.state_store import restore_realized_vol

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeBarsRepo:
    def __init__(self, bars: list[Bar]) -> None:
        self._bars = bars

    async def read_bars(
        self, interval: str, symbol: Symbol, start: datetime, end: datetime
    ) -> list[Bar]:
        return self._bars


def _bar(close: float, start: datetime) -> Bar:
    return Bar(
        symbol=Symbol("INFY"),
        bar_start=start,
        bar_end=start + timedelta(minutes=1),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1,
    )


def test_restore_realized_vol_replays_historical_closes() -> None:
    async def run() -> None:
        closes = [100.0, 101.0, 99.0, 102.0, 103.0]
        bars = [_bar(c, START + timedelta(minutes=i)) for i, c in enumerate(closes)]
        repo = _FakeBarsRepo(bars)

        vol = await restore_realized_vol(
            repo,
            Symbol("INFY"),
            "1m",
            window=3,
            lookback_start=START,
            as_of=START + timedelta(minutes=10),
        )

        # 5 closes -> 4 returns; a window of 3 keeps only the last 3.
        assert len(vol) == 3

    asyncio.run(run())


def test_restore_realized_vol_with_insufficient_history_stays_partial() -> None:
    async def run() -> None:
        bars = [_bar(100.0, START), _bar(101.0, START + timedelta(minutes=1))]
        repo = _FakeBarsRepo(bars)

        vol = await restore_realized_vol(
            repo,
            Symbol("INFY"),
            "1m",
            window=5,
            lookback_start=START,
            as_of=START + timedelta(minutes=10),
        )

        assert len(vol) == 1  # only one return computable from two bars

    asyncio.run(run())
