"""Belief hot copy over Redis: `belief:{symbol}:{horizon}` hash (PHASE-04 §6.4, TRD §8.5; wired
2026-10-13).

`ledger.belief_versions` remains the source of truth. This is a cache that lets a reader (the
dev dashboard, a future WebSocket belief channel) get "the latest belief for this symbol and
horizon" without a Postgres round trip, refreshed every time the EOD belief job persists a new
belief (`stocksense_auditor.beliefs.run_beliefs_for_day`). A reader that finds nothing here should
fall back to `BeliefRepository` — this store is never the only place a belief lives, and it is
never read from during a backfill (point-in-time correctness there depends on the ledger alone).
"""

from __future__ import annotations

import json
from typing import Any

from stocksense_data_access.redis import RedisClient


def belief_key(symbol: str, horizon: int) -> str:
    return f"belief:{symbol}:{horizon}"


MARKET_REGIME_KEY = "regime:market"


class BeliefHotCopy:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    async def set_belief(self, symbol: str, horizon: int, belief: dict[str, Any]) -> None:
        """Overwrite the hot copy for (symbol, horizon). `belief` must be JSON-serialisable
        (dates as ISO strings) — callers pass the same plain-dict shape `BeliefRepository.
        latest_beliefs` returns, so a reader can treat the two sources interchangeably."""
        payload = json.dumps(belief, default=str)
        await self._redis.hset(belief_key(symbol, horizon), {"data": payload})

    async def set_market_regime(self, regime: dict[str, str]) -> None:
        """The market's current regime, as the latest live daily run computed it."""
        await self._redis.hset(MARKET_REGIME_KEY, regime)

    async def get_belief(self, symbol: str, horizon: int) -> dict[str, Any] | None:
        fields = await self._redis.hgetall(belief_key(symbol, horizon))
        if "data" not in fields:
            return None
        return dict(json.loads(fields["data"]))
