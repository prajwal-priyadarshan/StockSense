"""Quarterly results (migration 0036). Shared market data."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import astuple, dataclass
from datetime import date, datetime

from stocksense_data_access.postgres import PostgresPool

_FIELDS = (
    "symbol, period_end, basis, published, revenue, net_profit, operating_profit, eps, source, url"
)


@dataclass(frozen=True)
class StoredResult:
    symbol: str
    period_end: date
    basis: str
    published: date
    revenue: float | None
    net_profit: float | None
    operating_profit: float | None
    eps: float | None
    source: str
    url: str | None


class FinancialsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save(self, results: Sequence[StoredResult], imported_at: datetime) -> None:
        async with self._pool.transaction() as conn:
            await conn.executemany(
                f"INSERT INTO market.financial_results ({_FIELDS}, imported_at) "
                "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11) "
                "ON CONFLICT (symbol, period_end, basis, published) DO UPDATE SET "
                "revenue = $5, net_profit = $6, operating_profit = $7, eps = $8, source = $9, "
                "url = $10, imported_at = $11",
                [(*astuple(r), imported_at) for r in results],
            )

    async def published_between(
        self, first: date, last: date, symbol: str | None = None
    ) -> list[StoredResult]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT {_FIELDS} FROM market.financial_results "
                "WHERE published BETWEEN $1 AND $2 AND ($3::text IS NULL OR symbol = $3) "
                "ORDER BY symbol, period_end, basis, published",
                first,
                last,
                symbol,
            )
        return [StoredResult(**dict(r)) for r in rows]
