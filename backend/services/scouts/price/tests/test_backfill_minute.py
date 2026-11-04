import asyncio
from datetime import date, datetime
from unittest.mock import AsyncMock

import pytest
from stocksense_domain import Symbol
from stocksense_price_scout.backfill_minute import (
    backfill_minute,
    date_windows,
    parse_minute_candle,
)


def test_date_windows_single_window_when_within_limit() -> None:
    windows = date_windows(date(2026, 1, 1), date(2026, 1, 10), window_days=60)
    assert windows == [(date(2026, 1, 1), date(2026, 1, 10))]


def test_date_windows_splits_across_the_60_day_limit() -> None:
    # Jan 1 -> Apr 1, 2026 spans 90 days, comfortably over the 60-day window.
    windows = date_windows(date(2026, 1, 1), date(2026, 4, 1), window_days=60)
    assert len(windows) == 2
    assert windows[0][0] == date(2026, 1, 1)
    assert (windows[0][1] - windows[0][0]).days == 59  # 60-day window: day 1 + 59 more
    assert windows[-1][1] == date(2026, 4, 1)


def test_date_windows_are_contiguous_and_non_overlapping() -> None:
    windows = date_windows(date(2026, 1, 1), date(2026, 6, 1), window_days=60)
    for (_, prev_end), (next_start, _) in zip(windows, windows[1:], strict=False):
        assert (next_start - prev_end).days == 1


def test_date_windows_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="must not be after"):
        date_windows(date(2026, 3, 1), date(2026, 1, 1))


def test_date_windows_single_day() -> None:
    single_day = date(2026, 1, 1)
    assert date_windows(single_day, single_day) == [(single_day, single_day)]


def test_parse_minute_candle() -> None:
    row = {
        "date": datetime(2026, 9, 23, 9, 15),
        "open": 100.0,
        "high": 101.0,
        "low": 99.5,
        "close": 100.5,
        "volume": 5000,
    }
    bar = parse_minute_candle(row, Symbol("INFY"))
    assert bar.open == 100.0
    assert bar.volume == 5000


def test_backfill_minute_loops_across_windows_and_writes_bars() -> None:
    async def run() -> None:
        kite = AsyncMock()
        row = {
            "date": datetime(2026, 1, 1, 9, 15),
            "open": 1,
            "high": 2,
            "low": 0.5,
            "close": 1.5,
            "volume": 10,
        }

        def fake_historical_data(token, start, end, interval):  # noqa: ANN001, ANN202
            return [row]

        kite.historical_data = fake_historical_data
        bars_repo = AsyncMock()

        count = await backfill_minute(
            kite, bars_repo, 408065, Symbol("INFY"), date(2026, 1, 1), date(2026, 4, 1)
        )

        assert count == 2  # two windows, one candle each
        assert bars_repo.write_bar.await_count == 2

    asyncio.run(run())


def test_backfill_minute_honours_a_smaller_provider_window() -> None:
    async def run() -> None:
        client = AsyncMock()
        windows: list[tuple[date, date]] = []

        def fake_historical_data(token, start, end, interval):  # noqa: ANN001, ANN202
            windows.append((start, end))
            return []

        client.historical_data = fake_historical_data

        await backfill_minute(
            client,
            AsyncMock(),
            2885,
            Symbol("RELIANCE"),
            date(2026, 1, 1),
            date(2026, 3, 1),  # 60 days
            window_days=30,  # Angel One's 1-minute cap
        )

        assert len(windows) == 2
        assert all((end - start).days <= 29 for start, end in windows)

    asyncio.run(run())
