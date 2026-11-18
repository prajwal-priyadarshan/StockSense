"""Redis client wrapper: hashes, sorted sets, pub/sub, locks and idempotency keys (TRD §8.5,
PHASE-01 §6.7.3)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

import redis.asyncio as aioredis
from redis.asyncio.client import PubSub

_RELEASE_IF_OWNER_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


_INCR_WITH_TTL_SCRIPT = """
local n = redis.call("incr", KEYS[1])
if n == 1 then redis.call("expire", KEYS[1], ARGV[1]) end
return n
"""


class RedisClient:
    def __init__(self, url: str) -> None:
        # decode_responses=True guarantees str (not bytes) at runtime; the stubs don't encode
        # that, hence the `cast()`s below on read paths.
        self._redis: aioredis.Redis = aioredis.from_url(url, decode_responses=True)

    async def close(self) -> None:
        await self._redis.aclose()

    async def ping(self) -> None:
        await self._redis.ping()

    # --- Hashes (e.g. `live:{symbol}`, `belief:{symbol}:{h}`) ---
    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        await self._redis.hset(key, mapping=mapping)  # type: ignore[arg-type]

    async def hgetall(self, key: str) -> dict[str, str]:
        return cast("dict[str, str]", await self._redis.hgetall(key))

    # --- Sorted sets (e.g. `screener:{list}`) ---
    async def zadd(self, key: str, mapping: dict[str, float]) -> None:
        await self._redis.zadd(key, mapping)

    async def zrange(self, key: str, start: int, stop: int, *, desc: bool = False) -> list[str]:
        return cast("list[str]", await self._redis.zrange(key, start, stop, desc=desc))

    async def replace_ranked(
        self,
        list_key: str,
        scores: dict[str, float],
        reasons_key: str,
        reasons: dict[str, str],
    ) -> None:
        """Replace a ranked list and its reasons in one transaction, so a reader never sees a list
        half old and half new, or an empty one between the delete and the write."""
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(list_key, reasons_key)
            if scores:
                pipe.zadd(list_key, scores)
                pipe.hset(reasons_key, mapping=reasons)  # type: ignore[arg-type]
            await pipe.execute()

    async def zrange_with_scores(
        self, key: str, start: int, stop: int, *, desc: bool = False
    ) -> list[tuple[str, float]]:
        raw = cast(
            "list[tuple[str, float]]",
            await self._redis.zrange(key, start, stop, desc=desc, withscores=True),
        )
        return [(str(member), float(score)) for member, score in raw]

    async def hmget(self, key: str, fields: list[str]) -> list[str | None]:
        return cast("list[str | None]", await self._redis.hmget(key, fields))

    # --- Pub/sub (e.g. `live:{symbol}`, `screener:*`, `alerts:{user}`, `orders:{user}`) ---
    async def publish(self, channel: str, message: str) -> None:
        await self._redis.publish(channel, message)

    @asynccontextmanager
    async def subscribe(self, *channels: str) -> AsyncIterator[PubSub]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(*channels)
        try:
            yield pubsub
        finally:
            await pubsub.unsubscribe(*channels)
            await pubsub.aclose()  # type: ignore[no-untyped-call]

    @asynccontextmanager
    async def psubscribe(self, *patterns: str) -> AsyncIterator[PubSub]:
        """Like `subscribe`, but for glob patterns (e.g. `live:*`) — messages come back with
        `type: "pmessage"` and both `pattern` and `channel` set."""
        pubsub = self._redis.pubsub()
        await pubsub.psubscribe(*patterns)
        try:
            yield pubsub
        finally:
            await pubsub.punsubscribe(*patterns)
            await pubsub.aclose()  # type: ignore[no-untyped-call]

    # --- Distributed locks (`lock:{name}`) ---
    async def try_acquire_lock(self, name: str, ttl_ms: int) -> str | None:
        """Try to acquire `lock:{name}`; returns a token to release it, or None if already held."""
        token = str(uuid.uuid4())
        acquired = await self._redis.set(f"lock:{name}", token, nx=True, px=ttl_ms)
        return token if acquired else None

    async def release_lock(self, name: str, token: str) -> None:
        """Release the lock only if `token` still holds it (never releases another owner's lock)."""
        await self._redis.eval(_RELEASE_IF_OWNER_SCRIPT, 1, f"lock:{name}", token)

    # --- Plain values (e.g. stored HTTP idempotency responses) ---
    async def get(self, key: str) -> str | None:
        return cast("str | None", await self._redis.get(key))

    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
        """True if the key was absent and is now set (an atomic claim)."""
        return bool(await self._redis.set(key, value, nx=True, ex=ttl_seconds))

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._redis.set(key, value, ex=ttl_seconds)

    async def scan_keys(self, pattern: str) -> list[str]:
        """Keys matching a glob, by cursor (never `KEYS`, which blocks the server)."""
        return [str(k) async for k in self._redis.scan_iter(match=pattern, count=500)]

    async def incr(self, key: str, ttl_seconds: int) -> int:
        """Atomically add one, setting the expiry on first use (a quota window counter)."""
        return int(await self._redis.eval(_INCR_WITH_TTL_SCRIPT, 1, key, ttl_seconds))

    async def delete(self, key: str) -> None:
        await self._redis.delete(key)

    # --- Idempotency (`idem:{consumer}:{event_id}`) ---
    async def mark_processed_if_new(self, consumer: str, event_id: str, ttl_seconds: int) -> bool:
        """True if this (consumer, event_id) pair was NOT already marked processed."""
        key = f"idem:{consumer}:{event_id}"
        return bool(await self._redis.set(key, "1", nx=True, ex=ttl_seconds))
