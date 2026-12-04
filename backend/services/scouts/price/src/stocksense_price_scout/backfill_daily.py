"""Historical daily bar backfill (PHASE-02 §6.3.1), provider-neutral via `MarketDataClient`.

**Unverified against a live account** in this build — the Kite path matches its documented
historical candle API (kite.trade/docs/connect/v3/historical/); neither provider has run for real.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta
from typing import Any

from stocksense_clock import IST
from stocksense_data_access import BarsRepository
from stocksense_domain import Bar, Symbol
from stocksense_market_data import MarketDataClient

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


# NSE closes at 15:30 IST; the closing prices settle in the minutes after.
SETTLED_AT = time(15, 45)


def session_is_finished(bar: Bar, now: datetime) -> bool:
    """The broker returns today's candle while the market is still trading. Only a session that
    has closed and settled may be stored: a stored bar is never overwritten."""
    day = bar.bar_start.astimezone(IST).date()
    local = now.astimezone(IST)
    return day < local.date() or (day == local.date() and local.time() >= SETTLED_AT)


async def fetch_daily_bars(
    client: MarketDataClient,
    instrument_token: int,
    symbol: Symbol,
    from_date: date,
    to_date: date,
    now: datetime,
) -> list[Bar]:
    """The finished daily bars in `[from_date, to_date]` as of `now`."""
    candles = await asyncio.to_thread(
        client.historical_data, instrument_token, from_date, to_date, "day"
    )
    bars = [parse_daily_candle(row, symbol) for row in candles]
    return [bar for bar in bars if session_is_finished(bar, now)]


async def backfill_daily(
    client: MarketDataClient,
    bars_repo: BarsRepository,
    instrument_token: int,
    symbol: Symbol,
    from_date: date,
    to_date: date,
    now: datetime,
) -> int:
    """Backfill daily bars for one instrument over `[from_date, to_date]`.

    `BarsRepository.write_bar` stamps each bar's `known_time` as its own `bar_end` — the session
    close, not "whenever this backfill happened to run" — so replays stay honest about what was
    actually knowable at each point in time (PHASE-02 §6.3.4).
    """
    bars = await fetch_daily_bars(client, instrument_token, symbol, from_date, to_date, now)
    for bar in bars:
        await bars_repo.write_bar("1d", bar)
    return len(bars)
