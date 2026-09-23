import asyncio
from unittest.mock import AsyncMock

from stocksense_data_access import RedisClient
from stocksense_events import IdempotencyGuard


def test_is_new_delegates_to_redis_with_group_and_ttl() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        redis.mark_processed_if_new.return_value = True
        guard = IdempotencyGuard(redis, group_id="belief-consumer", ttl_seconds=3600)

        result = await guard.is_new("evt-1")

        assert result is True
        redis.mark_processed_if_new.assert_awaited_once_with("belief-consumer", "evt-1", 3600)

    asyncio.run(run())


def test_is_new_returns_false_for_duplicate() -> None:
    async def run() -> None:
        redis = AsyncMock(spec=RedisClient)
        redis.mark_processed_if_new.return_value = False
        guard = IdempotencyGuard(redis, group_id="belief-consumer")

        assert await guard.is_new("evt-1") is False

    asyncio.run(run())
