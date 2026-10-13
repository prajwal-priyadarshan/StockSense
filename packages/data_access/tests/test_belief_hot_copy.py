import asyncio
import json
from datetime import date
from unittest.mock import AsyncMock

from stocksense_data_access import BeliefHotCopy, RedisClient


def test_set_belief_writes_a_json_hash_under_the_belief_key() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        store = BeliefHotCopy(redis)
        belief = {
            "symbol": "INFY",
            "horizon": 5,
            "issue_date": date(2026, 10, 6),
            "probabilities": {"rerate": 0.2, "range": 0.3, "derate": 0.5},
            "no_edge": False,
        }

        await store.set_belief("INFY", 5, belief)

        redis.hset.assert_awaited_once()
        key, mapping = redis.hset.await_args.args
        assert key == "belief:INFY:5"
        assert json.loads(mapping["data"]) == {
            "symbol": "INFY",
            "horizon": 5,
            "issue_date": "2026-10-06",  # dates serialise as ISO strings via default=str
            "probabilities": {"rerate": 0.2, "range": 0.3, "derate": 0.5},
            "no_edge": False,
        }

    asyncio.run(run())


def test_get_belief_reads_back_the_hash() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        redis.hgetall.return_value = {"data": json.dumps({"symbol": "INFY", "no_edge": True})}
        store = BeliefHotCopy(redis)

        result = await store.get_belief("INFY", 5)

        assert result == {"symbol": "INFY", "no_edge": True}
        redis.hgetall.assert_awaited_once_with("belief:INFY:5")

    asyncio.run(run())


def test_get_belief_returns_none_when_nothing_is_cached() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        redis.hgetall.return_value = {}
        store = BeliefHotCopy(redis)

        assert await store.get_belief("INFY", 5) is None

    asyncio.run(run())
