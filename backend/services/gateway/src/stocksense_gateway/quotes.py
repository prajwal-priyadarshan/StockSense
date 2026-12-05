"""One quote per symbol for the dashboard and the stock page, live when possible.

The price is the live last-traded price from Redis when the feed has one, otherwise the latest
daily close, so a stock stays viewable after hours or with the broker feed off. The day's change is
measured against the close of the session before the one the price belongs to: for a live price,
the session in which it was received (the broker also sends the last price on weekends and
holidays), and for a daily close, the close before it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from functools import cache
from typing import Any

from stocksense_clock import IST, load_holidays, price_session_date
from stocksense_domain import Symbol
from stocksense_schemas import BeliefSummaryModel, QuoteModel

DAILY_LOOKBACK = timedelta(days=15)  # enough sessions to span a long holiday break

_holidays = cache(load_holidays)


async def build_quote(
    state: Any,
    symbol: str,
    now: datetime,
    belief: BeliefSummaryModel | None = None,
) -> QuoteModel | None:
    """The quote for `symbol`, or None when there is neither a live price nor a daily close."""
    live = await state.live_state.get_quote(symbol)
    daily = await state.bars_repo.read_bars("1d", Symbol(symbol), now - DAILY_LOOKBACK, now)
    daily = sorted(daily, key=lambda bar: bar.bar_start)

    if live and live.get("ltp"):
        price = float(live["ltp"])
        received = live.get("recv_ts")
        seen_at = datetime.fromisoformat(received) if received else now
        session = price_session_date(seen_at, _holidays())
        earlier = [bar for bar in daily if bar.bar_start.astimezone(IST).date() < session]
        previous = earlier[-1].close if earlier else None
        volume = int(float(live.get("volume", 0) or 0))
        source = "live"
        as_of = now
    elif daily:
        last = daily[-1]
        price = last.close
        previous = daily[-2].close if len(daily) > 1 else None
        volume = int(last.volume)
        source = "close"
        as_of = last.bar_end
    else:
        return None

    change = price - previous if previous else 0.0
    change_pct = (change / previous) * 100 if previous else 0.0
    return QuoteModel(
        symbol=symbol,
        ltp=price,
        change=round(change, 2),
        change_pct=round(change_pct, 2),
        volume=volume,
        belief=belief,
        price_source=source,
        price_as_of=as_of,
    )
