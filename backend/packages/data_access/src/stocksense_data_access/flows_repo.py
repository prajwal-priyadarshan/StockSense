"""Bulk and block deals, the periods their files cover, and institutional money (migration 0037).
Shared market data."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass
from datetime import date, datetime, timedelta

from stocksense_data_access.postgres import PostgresPool

# Periods this close together leave only a weekend or holiday between them.
JOINS = timedelta(days=5)


@dataclass(frozen=True)
class StoredDeal:
    symbol: str
    trade_date: date
    kind: str
    client: str
    side: str
    quantity: float
    price: float


@dataclass(frozen=True)
class StoredInstitutional:
    trade_date: date
    category: str
    net_value: float


def latest_run(periods: Iterable[tuple[date, date]]) -> tuple[date, date] | None:
    """The unbroken stretch of days that ends latest."""
    run: tuple[date, date] | None = None
    for start, end in sorted(periods):
        joins = run is not None and start <= run[1] + JOINS
        run = (run[0], max(run[1], end)) if run and joins else (start, end)
    return run


class FlowsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save_deals(
        self,
        kind: str,
        deals: Sequence[StoredDeal],
        from_date: date,
        through_date: date,
        imported_at: datetime,
    ) -> None:
        async with self._pool.transaction() as conn:
            await conn.executemany(
                "INSERT INTO market.deals (symbol, trade_date, kind, client, side, quantity, "
                "price, imported_at) VALUES ($1,$2,$3,$4,$5,$6,$7,$8) ON CONFLICT DO NOTHING",
                [(*astuple(d), imported_at) for d in deals],
            )
            await conn.execute(
                "INSERT INTO market.deal_coverage (kind, from_date, through_date, imported_at) "
                "VALUES ($1,$2,$3,$4) ON CONFLICT DO NOTHING",
                kind,
                from_date,
                through_date,
                imported_at,
            )

    async def save_institutional(
        self, figures: Sequence[StoredInstitutional], imported_at: datetime
    ) -> None:
        async with self._pool.transaction() as conn:
            await conn.executemany(
                "INSERT INTO market.institutional_flows (trade_date, category, net_value, "
                "imported_at) VALUES ($1,$2,$3,$4) ON CONFLICT (trade_date, category) "
                "DO UPDATE SET net_value = $3, imported_at = $4",
                [(*astuple(f), imported_at) for f in figures],
            )

    async def deals_between(
        self, first: date, last: date, symbol: str | None = None
    ) -> list[StoredDeal]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT symbol, trade_date, kind, client, side, quantity, price "
                "FROM market.deals WHERE trade_date BETWEEN $1 AND $2 "
                "AND ($3::text IS NULL OR symbol = $3) "
                "ORDER BY symbol, trade_date, kind, client, side, quantity, price",
                first,
                last,
                symbol,
            )
        return [StoredDeal(**dict(r)) for r in rows]

    async def coverage(self, as_of: date) -> tuple[date, date] | None:
        """The latest stretch, as known for `as_of`, that every kind of deal imported covers."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT kind, from_date, through_date FROM market.deal_coverage "
                "WHERE from_date <= $1",
                as_of,
            )
        runs = [
            latest_run(
                (r["from_date"], min(r["through_date"], as_of)) for r in rows if r["kind"] == kind
            )
            for kind in {r["kind"] for r in rows}
        ]
        covered = [r for r in runs if r]
        if not covered:
            return None
        start, end = max(s for s, _ in covered), min(e for _, e in covered)
        return (start, end) if start <= end else None

    async def institutional_between(self, first: date, last: date) -> list[StoredInstitutional]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT trade_date, category, net_value FROM market.institutional_flows "
                "WHERE trade_date BETWEEN $1 AND $2 ORDER BY trade_date, category",
                first,
                last,
            )
        return [StoredInstitutional(**dict(r)) for r in rows]
