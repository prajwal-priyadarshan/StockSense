"""TimescaleDB writers for finalized bars and computed features (PHASE-02 §6.6.1). Thin wrappers
over `packages/data_access` repositories, named for what the stream engine actually writes.
"""

from __future__ import annotations

from stocksense_data_access import BarsRepository, BitemporalRepository, PostgresPool
from stocksense_domain import Bar


class BarWriter:
    def __init__(self, bars_repo: BarsRepository) -> None:
        self._bars_repo = bars_repo

    async def write(self, interval: str, bar: Bar) -> None:
        await self._bars_repo.write_bar(interval, bar)


class FeaturesWriter:
    def __init__(self, pool: PostgresPool) -> None:
        self._features_1m = BitemporalRepository(pool, table="market.features_1m")
        self._features_1d = BitemporalRepository(pool, table="market.features_1d")

    async def write_1m(self, columns: dict[str, object]) -> None:
        await self._features_1m.insert_fact(columns)

    async def write_1d(self, columns: dict[str, object]) -> None:
        await self._features_1d.insert_fact(columns)
