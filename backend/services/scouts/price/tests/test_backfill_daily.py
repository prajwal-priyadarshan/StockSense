import asyncio
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

from stocksense_domain import Symbol
from stocksense_price_scout.backfill_daily import backfill_daily, parse_daily_candle


def test_parse_daily_candle() -> None:
    row = {
        "date": datetime(2026, 9, 23),
        "open": 100.0,
        "high": 105.0,
        "low": 98.0,
        "close": 103.0,
        "volume": 1_000_000,
    }
    bar = parse_daily_candle(row, Symbol("INFY"))
    assert bar.close == 103.0
    assert bar.symbol.value == "INFY"


def test_parse_daily_candle_accepts_iso_string_dates() -> None:
    row = {
        "date": "2026-09-23T00:00:00+05:30",
        "open": 1,
        "high": 2,
        "low": 0.5,
        "close": 1.5,
        "volume": 1,
    }
    bar = parse_daily_candle(row, Symbol("INFY"))
    assert bar.open == 1.0


def test_backfill_daily_writes_one_bar_per_candle() -> None:
    async def run() -> None:
        kite = AsyncMock()
        rows = [
            {
                "date": datetime(2026, 1, d),
                "open": 1,
                "high": 2,
                "low": 0.5,
                "close": 1.5,
                "volume": 10,
            }
            for d in (1, 2, 3)
        ]
        kite.historical_data = lambda *args: rows  # noqa: ARG005
        bars_repo = AsyncMock()

        count = await backfill_daily(
            kite,
            bars_repo,
            408065,
            Symbol("INFY"),
            date(2026, 1, 1),
            date(2026, 1, 3),
            datetime(2026, 1, 5, 12, 0, tzinfo=UTC),
        )

        assert count == 3
        assert bars_repo.write_bar.await_count == 3
        interval = bars_repo.write_bar.await_args_list[0].args[0]
        assert interval == "1d"

    asyncio.run(run())
