"""The daily refresh: pull recent daily bars for the universe and report how complete they are.

This is what the scheduled end-of-day run calls before it forecasts. The first backfill filled
history once; nothing refreshed it afterwards, so by the time anyone looked the newest bar was
weeks old. A short look-back (days, not a year) keeps the run fast and still heals a gap left by
a missed day or a broker hiccup, because `write_bar` ignores bars it already has.

Corporate actions: Angel One returns history already adjusted for splits and bonuses (checked on
3 December 2026 against six of them, from RELIANCE in October 2024 to KOTAKBANK in January 2026),
so no adjustment factor is applied here. The danger is a *new* split: later bars arrive on the new
scale while the stored ones keep the old, which reads as a crash. So when the broker's close for an
already stored session differs sharply from the stored one, the symbol's whole stored history is
fetched again and overwritten.

The restatement can come days after the action. While the stored history still has a step of 30
percent or more, the compared window reaches back to before it, however long the provider takes.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from stocksense_clock import IST
from stocksense_data_access import BarsRepository, PostgresPool
from stocksense_domain import Bar, Symbol, latest_price_jump
from stocksense_market_data import MarketDataClient

from stocksense_price_scout.backfill_daily import fetch_daily_bars

MIN_COVERAGE = 0.9  # a day with bars for fewer than this share of the universe is not ready
# Angel One rate-limits historical calls; a symbol that fails in the 50-symbol loop usually works
# a moment later (GRASIM missed six sessions this way in November 2026). Failures get one retry.
RETRY_DELAY_SECONDS = 2.0
# A stored close that the broker now reports more than this far away has been restated. Ordinary
# end-of-day corrections are a fraction of a percent; the smallest common bonus (1:10) moves 9%.
RESTATED_THRESHOLD = 0.05
# How far back to look for a stored step that still awaits the provider's restatement.
JUMP_SEARCH_DAYS = 140

logger = logging.getLogger(__name__)


def restated(stored: list[Bar], fetched: list[Bar]) -> bool:
    """True when the broker's close for a session already stored has moved sharply."""
    known = {bar.bar_start: bar.close for bar in stored}
    return any(
        bar.bar_start in known
        and known[bar.bar_start] > 0
        and abs(bar.close / known[bar.bar_start] - 1.0) > RESTATED_THRESHOLD
        for bar in fetched
    )


@dataclass(frozen=True)
class RefreshResult:
    as_of: date
    universe: int
    with_bar_today: int
    written: int
    failed: tuple[str, ...]
    restated: tuple[str, ...] = ()  # symbols whose stored history was rewritten

    @property
    def coverage(self) -> float:
        return self.with_bar_today / self.universe if self.universe else 0.0

    @property
    def ready(self) -> bool:
        return self.coverage >= MIN_COVERAGE


async def refresh_daily(
    client: MarketDataClient,
    postgres: PostgresPool,
    universe: list[tuple[int, str]],
    *,
    as_of: date,
    now: datetime,
    lookback_days: int = 10,
    retry_delay: float = RETRY_DELAY_SECONDS,
) -> RefreshResult:
    """Fetch `lookback_days` of daily bars for each symbol, then count who has a bar for `as_of`.
    One symbol failing never stops the rest. Failed symbols are retried once after `retry_delay`;
    what still fails is logged with its error, reported, and counted against coverage."""
    bars = BarsRepository(postgres)
    written = 0
    rewritten: list[str] = []

    async def fetch(instrument_token: int, symbol: str) -> int:
        name = Symbol(symbol)
        start = now.date() - timedelta(days=lookback_days)
        recent = await bars.read_bars("1d", name, now - timedelta(days=JUMP_SEARCH_DAYS), now)
        jump = latest_price_jump(
            [bar.bar_start.astimezone(IST).date() for bar in recent], [bar.close for bar in recent]
        )
        if jump is not None:
            logger.warning("daily_price_jump", extra={"symbol": symbol, "detail": jump.describe()})
            start = min(start, jump.day - timedelta(days=lookback_days))
        fresh = await fetch_daily_bars(client, instrument_token, name, start, now.date(), now)
        window_start = datetime.combine(start, datetime.min.time(), tzinfo=IST)
        stored = [bar for bar in recent if bar.bar_start >= window_start]
        if restated(stored, fresh):
            first = await bars.first_bar_start("1d", name)
            assert first is not None  # a restated bar is a stored bar
            history = await fetch_daily_bars(
                client, instrument_token, name, first.astimezone(IST).date(), now.date(), now
            )
            for bar in history:
                await bars.replace_bar("1d", bar)
            logger.warning("daily_history_restated", extra={"symbol": symbol, "bars": len(history)})
            rewritten.append(symbol)
            return len(history)
        for bar in fresh:
            await bars.write_bar("1d", bar)
        return len(fresh)

    retry: list[tuple[int, str]] = []
    for instrument_token, symbol in universe:
        try:
            written += await fetch(instrument_token, symbol)
        except Exception:  # noqa: BLE001 - retried below; carry on with the other symbols
            retry.append((instrument_token, symbol))
    failed: list[str] = []
    if retry:
        await asyncio.sleep(retry_delay)
    for instrument_token, symbol in retry:
        try:
            written += await fetch(instrument_token, symbol)
        except Exception as error:  # noqa: BLE001 - report it and carry on
            logger.warning(
                "daily_refresh_failed",
                extra={"symbol": symbol, "error": f"{type(error).__name__}: {error}"},
            )
            failed.append(symbol)
    day_start = datetime.combine(as_of, datetime.min.time(), tzinfo=IST)
    async with postgres.connection() as conn:
        have = await conn.fetchval(
            "SELECT count(DISTINCT symbol) FROM market.bars_1d "
            "WHERE bar_start >= $1 AND bar_start < $2",
            day_start,
            day_start + timedelta(days=1),
        )
    return RefreshResult(
        as_of,
        len(universe),
        int(have or 0),
        written,
        tuple(sorted(failed)),
        tuple(sorted(rewritten)),
    )
