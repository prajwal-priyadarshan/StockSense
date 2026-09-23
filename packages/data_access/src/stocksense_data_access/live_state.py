"""Live hot-state helpers over Redis: `live:{symbol}` hash + pub/sub (TRD §8.5, PHASE-02
§6.5.5).
"""

from __future__ import annotations

import json

from stocksense_data_access.redis import RedisClient


class LiveStateStore:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    async def update_quote(self, symbol: str, fields: dict[str, str]) -> None:
        """Write the latest quote/indicator fields for `symbol` and publish the update."""
        key = f"live:{symbol}"
        await self._redis.hset(key, fields)
        await self._redis.publish(key, json.dumps(fields))

    async def get_quote(self, symbol: str) -> dict[str, str]:
        return await self._redis.hgetall(f"live:{symbol}")
