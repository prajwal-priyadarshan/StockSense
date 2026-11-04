import asyncio
import json
from unittest.mock import AsyncMock

from stocksense_data_access import LiveStateStore, RedisClient


def test_update_quote_writes_hash_and_publishes() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        store = LiveStateStore(redis)

        await store.update_quote("INFY", {"ltp": "1500.5"})

        redis.hset.assert_awaited_once_with("live:INFY", {"ltp": "1500.5"})
        redis.publish.assert_awaited_once_with("live:INFY", json.dumps({"ltp": "1500.5"}))

    asyncio.run(run())


def test_get_quote_reads_hash() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        redis.hgetall.return_value = {"ltp": "1500.5"}
        store = LiveStateStore(redis)

        result = await store.get_quote("INFY")

        assert result == {"ltp": "1500.5"}
        redis.hgetall.assert_awaited_once_with("live:INFY")

    asyncio.run(run())
