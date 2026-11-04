"""Watchlist repository (`app.watchlists`) - TRD §8.1, PHASE-02 §6.8 `/v1/watchlist`.

Bitemporal like everything else: setting a new watchlist inserts a new row, it never updates one
in place — `current()` reads the row with the greatest `known_time`.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime

from stocksense_data_access.bitemporal import BitemporalRepository
from stocksense_data_access.postgres import PostgresPool


class WatchlistRepository(BitemporalRepository):
    def __init__(self, pool: PostgresPool) -> None:
        super().__init__(pool, table="app.watchlists")

    async def set_watchlist(
        self, user_id: uuid.UUID, symbols: list[str], known_time: datetime
    ) -> None:
        await self.insert_fact(
            {"user_id": user_id, "symbols": json.dumps(symbols), "known_time": known_time}
        )

    async def current(self, user_id: uuid.UUID, as_of: datetime) -> list[str]:
        rows = await self.select_as_of(as_of, extra_where="user_id = $1", extra_params=(user_id,))
        if not rows:
            return []
        latest = max(rows, key=lambda r: r["known_time"])
        symbols = latest["symbols"]
        return list(json.loads(symbols)) if isinstance(symbols, str) else list(symbols)
