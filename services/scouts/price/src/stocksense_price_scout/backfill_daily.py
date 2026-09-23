"""Historical daily bar backfill (PHASE-02 §6.3.1).

**Unverified against a live account** in this build — matches Kite Connect's documented
historical candle API (kite.trade/docs/connect/v3/historical/), but this has never actually run.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from kiteconnect import KiteConnect
from stocksense_data_access import BarsRepository
from stocksense_domain import Bar, Symbol

from stocksense_price_scout._kite_dates import parse_kite_date


def parse_daily_candle(row: dict[str, Any], symbol: Symbol) -> Bar:
    bar_start = parse_kite_date(row["date"])
    return Bar(
        symbol=symbol,
        bar_start=bar_start,
        bar_end=bar_start + timedelta(days=1),
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume=int(row["volume"]),
        is_final=True,
    )


async def backfill_daily(
    kite: KiteConnect,
    bars_repo: BarsRepository,
    instrument_token: int,
    symbol: Symbol,
    from_date: date,
    to_date: date,
) -> int:
    """Backfill daily bars for one instrument over `[from_date, to_date]`.

    Each bar's `known_time` (via `Bar`/`BarsRepository`, which stamps it at write time) reflects
    when it's actually being written, not a fabricated historical "as of" — the honest
    `known_time` for backfilled data is a service-level policy the write path enforces
    consistently (PHASE-02 §6.3.4); this function only shapes the price data itself.
    """
    candles = await asyncio.to_thread(
        kite.historical_data, instrument_token, from_date, to_date, "day"
    )
    count = 0
    for row in candles:
        await bars_repo.write_bar("1d", parse_daily_candle(row, symbol))
        count += 1
    return count
