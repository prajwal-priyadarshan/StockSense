"""Bars repository: writes/reads OHLCV bars in TimescaleDB (`market.bars_1s/1m/1d`) - PHASE-02
§6.6.

`known_time` is always the bar's own `bar_end`, for both live and backfilled bars: a bar becomes
knowable the instant its session closes, never before, and — for backfilled data especially —
never at "whenever the backfill script happened to run" (PHASE-02 §6.3.4: backfilled bars must
carry their true historical `known_time`, or replays would have look-ahead bias baked in).
"""

from __future__ import annotations

from datetime import date, datetime

from stocksense_domain import Bar, Symbol

from stocksense_data_access.postgres import PostgresPool

_TABLE_BY_INTERVAL = {
    "1s": "market.bars_1s",
    "1m": "market.bars_1m",
    "1d": "market.bars_1d",
}


class BarsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def write_bar(self, interval: str, bar: Bar) -> None:
        """Store a bar once. A bar already stored is left as it is."""
        await self._insert(interval, bar, "ON CONFLICT (symbol, bar_start) DO NOTHING")

    async def replace_bar(self, interval: str, bar: Bar) -> None:
        """Store a bar, overwriting the prices of one already stored. Only for a provider that has
        restated its history (a split or bonus rescales every earlier price)."""
        await self._insert(
            interval,
            bar,
            "ON CONFLICT (symbol, bar_start) DO UPDATE SET open = EXCLUDED.open, "
            "high = EXCLUDED.high, low = EXCLUDED.low, close = EXCLUDED.close, "
            "volume = EXCLUDED.volume, vwap = EXCLUDED.vwap",
        )

    async def latest_session(self, as_of: datetime) -> date | None:
        """The newest session (IST date) with daily bars for most of the universe: at least 90
        percent as many symbols as the fullest session of the previous 60 days, so one stock
        fetched early does not make the data look fresh."""
        query = (
            "WITH days AS (SELECT (bar_start AT TIME ZONE 'Asia/Kolkata')::date AS d, "
            "count(*) AS n FROM market.bars_1d WHERE bar_start <= $1 "
            "AND bar_start > $1 - interval '60 days' GROUP BY 1) "
            "SELECT d FROM days WHERE n >= 0.9 * (SELECT max(n) FROM days) ORDER BY d DESC LIMIT 1"
        )
        async with self._pool.connection() as conn:
            value = await conn.fetchval(query, as_of)
        return value if isinstance(value, date) else None

    async def first_bar_start(self, interval: str, symbol: Symbol) -> datetime | None:
        table = _TABLE_BY_INTERVAL[interval]
        query = f"SELECT min(bar_start) FROM {table} WHERE symbol = $1"  # noqa: S608 - allowlist
        async with self._pool.connection() as conn:
            value = await conn.fetchval(query, symbol.value)
        return value if isinstance(value, datetime) else None

    async def _insert(self, interval: str, bar: Bar, on_conflict: str) -> None:
        table = _TABLE_BY_INTERVAL[interval]
        query = (
            f"INSERT INTO {table} "  # noqa: S608 - table is looked up from a fixed allowlist
            "(symbol, bar_start, bar_end, open, high, low, close, volume, vwap, trades, "
            "is_final, known_time) "
            f"VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12) {on_conflict}"
        )
        async with self._pool.connection() as conn:
            await conn.execute(
                query,
                bar.symbol.value,
                bar.bar_start,
                bar.bar_end,
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                bar.volume,
                bar.vwap,
                bar.trades,
                bar.is_final,
                bar.bar_end,
            )

    async def read_bars(
        self, interval: str, symbol: Symbol, start: datetime, end: datetime
    ) -> list[Bar]:
        table = _TABLE_BY_INTERVAL[interval]
        query = (
            "SELECT symbol, bar_start, bar_end, open, high, low, close, volume, vwap, trades, "
            f"is_final FROM {table} "  # noqa: S608 - table is looked up from a fixed allowlist
            "WHERE symbol = $1 AND bar_start >= $2 AND bar_start < $3 ORDER BY bar_start"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol.value, start, end)
        return [
            Bar(
                symbol=Symbol(row["symbol"]),
                bar_start=row["bar_start"],
                bar_end=row["bar_end"],
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                volume=row["volume"],
                vwap=row["vwap"],
                trades=row["trades"],
                is_final=row["is_final"],
            )
            for row in rows
        ]
