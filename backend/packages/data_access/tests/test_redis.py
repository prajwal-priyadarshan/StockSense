import asyncio
from unittest.mock import AsyncMock, MagicMock

from stocksense_data_access.redis import RedisClient


def _client_with_mock() -> tuple[RedisClient, AsyncMock]:
    client = RedisClient("redis://localhost:6379/0")
    mock = AsyncMock()
    client._redis = mock  # noqa: SLF001 - swapping the underlying client is the intended test seam
    return client, mock


def test_hset_and_hgetall_delegate_to_redis() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.hgetall.return_value = {"ltp": "123.4"}

        await client.hset("live:INFY", {"ltp": "123.4"})
        mock.hset.assert_awaited_once_with("live:INFY", mapping={"ltp": "123.4"})

        result = await client.hgetall("live:INFY")
        assert result == {"ltp": "123.4"}

    asyncio.run(run())


def test_try_acquire_lock_returns_token_on_success_and_none_on_conflict() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()

        mock.set.return_value = True
        token = await client.try_acquire_lock("belief-engine:INFY", ttl_ms=5000)
        assert token is not None
        mock.set.assert_awaited_once_with("lock:belief-engine:INFY", token, nx=True, px=5000)

        mock.set.return_value = False
        token2 = await client.try_acquire_lock("belief-engine:INFY", ttl_ms=5000)
        assert token2 is None

    asyncio.run(run())


def test_release_lock_runs_compare_and_delete_script() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        await client.release_lock("belief-engine:INFY", "token-123")

        mock.eval.assert_awaited_once()
        args = mock.eval.await_args.args
        assert args[1] == 1
        assert args[2] == "lock:belief-engine:INFY"
        assert args[3] == "token-123"

    asyncio.run(run())


def test_mark_processed_if_new_uses_idem_key_and_nx() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.set.return_value = True

        is_new = await client.mark_processed_if_new("belief-consumer", "evt-1", ttl_seconds=3600)

        assert is_new is True
        mock.set.assert_awaited_once_with("idem:belief-consumer:evt-1", "1", nx=True, ex=3600)

    asyncio.run(run())


def test_subscribe_subscribes_and_cleans_up_on_exit() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        pubsub_mock = AsyncMock()
        mock.pubsub = MagicMock(return_value=pubsub_mock)  # `pubsub()` itself is sync

        async with client.subscribe("live:INFY") as pubsub:
            assert pubsub is pubsub_mock
            pubsub_mock.subscribe.assert_awaited_once_with("live:INFY")

        pubsub_mock.unsubscribe.assert_awaited_once_with("live:INFY")
        pubsub_mock.aclose.assert_awaited_once()

    asyncio.run(run())


def test_psubscribe_subscribes_to_a_pattern_and_cleans_up_on_exit() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        pubsub_mock = AsyncMock()
        mock.pubsub = MagicMock(return_value=pubsub_mock)  # `pubsub()` itself is sync

        async with client.psubscribe("live:*") as pubsub:
            assert pubsub is pubsub_mock
            pubsub_mock.psubscribe.assert_awaited_once_with("live:*")

        pubsub_mock.punsubscribe.assert_awaited_once_with("live:*")
        pubsub_mock.aclose.assert_awaited_once()

    asyncio.run(run())


def test_mark_processed_if_new_returns_false_when_already_marked() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.set.return_value = None  # SET NX returns None when the key already exists

        is_new = await client.mark_processed_if_new("belief-consumer", "evt-1", ttl_seconds=3600)
        assert is_new is False

    asyncio.run(run())
