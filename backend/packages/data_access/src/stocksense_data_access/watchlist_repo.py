"""Watchlist repository (`app.watchlists`) - TRD §8.1, PHASE-02 §6.8 `/v1/watchlist`.

Class T and bitemporal: setting a new watchlist inserts a new row, it never updates one in place;
`current()` reads the row with the greatest `known_time`. Every method takes the `TenantContext`
first and runs inside `with_tenant`, so row-level security scopes it to the tenant.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime

from stocksense_tenancy import TenantContext, with_tenant

from stocksense_data_access.postgres import PostgresPool


class WatchlistRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def set_watchlist(
        self, ctx: TenantContext, user_id: uuid.UUID, symbols: list[str], known_time: datetime
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO app.watchlists (user_id, symbols, known_time) VALUES ($1, $2, $3)",
                user_id,
                json.dumps(symbols),
                known_time,
            )

    async def current(self, ctx: TenantContext, user_id: uuid.UUID, as_of: datetime) -> list[str]:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT symbols FROM app.watchlists WHERE user_id = $1 AND known_time <= $2 "
                "ORDER BY known_time DESC LIMIT 1",
                user_id,
                as_of,
            )
        if row is None:
            return []
        symbols = row["symbols"]
        return list(json.loads(symbols)) if isinstance(symbols, str) else list(symbols)

    async def active_symbols_by_tenant(self, as_of: datetime) -> dict[uuid.UUID, set[str]]:
        """Every active workspace's watched symbols, for the tick ingestor's union. Uses the one
        function that crosses tenants (`platform.active_watchlist_symbols`), which returns only
        workspace and symbol, so no tenant can learn more than that from another."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT tenant_id, symbol FROM platform.active_watchlist_symbols($1)", as_of
            )
        out: dict[uuid.UUID, set[str]] = {}
        for row in rows:
            out.setdefault(row["tenant_id"], set()).add(str(row["symbol"]))
        return out
