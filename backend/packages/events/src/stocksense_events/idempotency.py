"""Consumer idempotency guard: `idem:{group}:{event_id}` in Redis (TRD §8.5, PHASE-01 §6.6.2).

This is the fast, TTL-bounded check. Durable exactly-once *effects* additionally rely on a unique
constraint at the database layer (e.g. a unique `event_id` column) — this guard alone cannot
survive a Redis flush, so handlers writing to Postgres should still make their own writes
idempotent (upsert on a natural key, or a unique index on `event_id`).
"""

from __future__ import annotations

from stocksense_data_access import RedisClient

_DEFAULT_TTL_SECONDS = 7 * 24 * 3600  # one week: long enough to outlast any reasonable outage


class IdempotencyGuard:
    def __init__(
        self, redis: RedisClient, group_id: str, ttl_seconds: int = _DEFAULT_TTL_SECONDS
    ) -> None:
        self._redis = redis
        self._group_id = group_id
        self._ttl_seconds = ttl_seconds

    async def is_new(self, event_id: str) -> bool:
        """True if `event_id` has not already been processed by this consumer group."""
        return await self._redis.mark_processed_if_new(self._group_id, event_id, self._ttl_seconds)
