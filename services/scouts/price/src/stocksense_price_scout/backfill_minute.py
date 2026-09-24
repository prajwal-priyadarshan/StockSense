"""Historical minute bar backfill, looping across the provider's max minute-candle window per
request — 60 days on Kite (`docs/research/broker.md` V4), 30 on Angel One
(`docs/research/angel-one.md`) — PHASE-02 §6.3.2. Provider-neutral via `MarketDataClient`.

**Unverified against a live account** in this build — candle-shape parsing follows each
provider's documented API but has never run for real; the windowing logic itself is pure and
fully unit-tested regardless.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from stocksense_data_access import BarsRepository
from stocksense_domain import Bar, Symbol
from stocksense_market_data import MarketDataClient

from stocksense_price_scout._kite_dates import parse_kite_date

MAX_MINUTE_LOOKBACK_DAYS = 60  # Kite: docs/research/broker.md V4 (Angel One: 30, see main.py)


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
    bar_start = parse_kite_date(row["date"])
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
    client: MarketDataClient,
    bars_repo: BarsRepository,
    instrument_token: int,
    symbol: Symbol,
    from_date: date,
    to_date: date,
    window_days: int = MAX_MINUTE_LOOKBACK_DAYS,
) -> int:
    count = 0
    for window_start, window_end in date_windows(from_date, to_date, window_days):
        candles = await asyncio.to_thread(
            client.historical_data, instrument_token, window_start, window_end, "minute"
        )
        for row in candles:
            await bars_repo.write_bar("1m", parse_minute_candle(row, symbol))
            count += 1
    return count
