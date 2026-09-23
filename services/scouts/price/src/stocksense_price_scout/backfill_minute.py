"""Historical minute bar backfill, looping across the API's 60-day max lookback per request for
minute granularity — verified in `docs/research/broker.md` (V4) — PHASE-02 §6.3.2.

**Unverified against a live account** in this build — the candle-shape parsing matches Kite
Connect's documented historical API, but this has never actually run; the 60-day windowing logic
itself is pure and fully unit-tested regardless.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from kiteconnect import KiteConnect
from stocksense_data_access import BarsRepository
from stocksense_domain import Bar, Symbol

MAX_MINUTE_LOOKBACK_DAYS = 60  # docs/research/broker.md V4


def date_windows(
    from_date: date, to_date: date, window_days: int = MAX_MINUTE_LOOKBACK_DAYS
) -> list[tuple[date, date]]:
    """Split `[from_date, to_date]` into consecutive `window_days`-sized windows."""
    if from_date > to_date:
        raise ValueError("from_date must not be after to_date")
    windows = []
    current = from_date
    while current <= to_date:
        window_end = min(current + timedelta(days=window_days - 1), to_date)
        windows.append((current, window_end))
        current = window_end + timedelta(days=1)
    return windows


def parse_minute_candle(row: dict[str, Any], symbol: Symbol) -> Bar:
    raw_date = row["date"]
    bar_start = (
        raw_date if isinstance(raw_date, datetime) else datetime.fromisoformat(str(raw_date))
    )
    return Bar(
        symbol=symbol,
        bar_start=bar_start,
        bar_end=bar_start + timedelta(minutes=1),
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume=int(row["volume"]),
        is_final=True,
    )


async def backfill_minute(
    kite: KiteConnect,
    bars_repo: BarsRepository,
    instrument_token: int,
    symbol: Symbol,
    from_date: date,
    to_date: date,
) -> int:
    count = 0
    for window_start, window_end in date_windows(from_date, to_date):
        candles = await asyncio.to_thread(
            kite.historical_data, instrument_token, window_start, window_end, "minute"
        )
        for row in candles:
            await bars_repo.write_bar("1m", parse_minute_candle(row, symbol))
            count += 1
    return count
