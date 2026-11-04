"""Universe repository (`app.universes`) - PHASE-02 §6.2.3. Insert-only versioned symbol lists:
publishing a new list is a new `version` row, never an edit."""

from __future__ import annotations

import json
from datetime import datetime

from stocksense_data_access.bitemporal import BitemporalRepository
from stocksense_data_access.postgres import PostgresPool


class UniversesRepository(BitemporalRepository):
    def __init__(self, pool: PostgresPool) -> None:
        super().__init__(pool, table="app.universes")

    async def publish(self, name: str, tier: str, symbols: list[str], known_time: datetime) -> int:
        """Insert `symbols` as the next version of universe `name`; returns that version."""
        latest = await self._latest_row(name, known_time)
        version = 1 if latest is None else int(latest["version"]) + 1
        await self.insert_fact(
            {
                "name": name,
                "tier": tier,
                "symbols": json.dumps(symbols),
                "version": version,
                "known_time": known_time,
            }
        )
        return version

    async def current(self, name: str, as_of: datetime) -> list[str]:
        """Symbols of the newest version known at `as_of`; empty if none published."""
        latest = await self._latest_row(name, as_of)
        if latest is None:
            return []
        symbols = latest["symbols"]
        return list(json.loads(symbols)) if isinstance(symbols, str) else list(symbols)

    async def _latest_row(self, name: str, as_of: datetime) -> dict | None:  # type: ignore[type-arg]
        rows = await self.select_as_of(as_of, extra_where="name = $1", extra_params=(name,))
        if not rows:
            return None
        return dict(max(rows, key=lambda r: r["version"]))
