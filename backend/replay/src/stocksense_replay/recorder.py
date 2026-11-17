"""Recorder: dumps recorded topics to JSONL in the object store, for later replay
(PHASE-01 §6.10.2).

This builds the small, fixed datasets `replay/manifests/*.yaml` point at — it is not a
long-running production recorder (that becomes a real need once there's live data worth
recording continuously, a later-phase concern).
"""

from __future__ import annotations

import asyncio

from aiokafka import AIOKafkaConsumer
from stocksense_data_access import ObjectStoreClient


async def _consume_until_idle(
    brokers: str, topic: str, group_id: str, *, max_messages: int, idle_timeout_seconds: float
) -> list[bytes]:
    """Collect up to `max_messages` raw values from `topic`, stopping early once nothing new
    arrives for `idle_timeout_seconds` — recording targets a small, finite fixture, not a stream."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=brokers,
        group_id=group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    messages: list[bytes] = []
    try:
        while len(messages) < max_messages:
            try:
                record = await asyncio.wait_for(consumer.getone(), timeout=idle_timeout_seconds)
            except TimeoutError:
                break
            messages.append(record.value)
    finally:
        await consumer.stop()
    return messages


async def record_topic(
    object_store: ObjectStoreClient,
    brokers: str,
    topic: str,
    group_id: str,
    *,
    max_messages: int = 10_000,
    idle_timeout_seconds: float = 5.0,
) -> str:
    """Record `topic` to a single JSONL blob (one raw event per line, arrival order).

    Returns the blob's `raw_ref` — put that in the manifest's `topics[].raw_ref`.
    """
    messages = await _consume_until_idle(
        brokers,
        topic,
        group_id,
        max_messages=max_messages,
        idle_timeout_seconds=idle_timeout_seconds,
    )
    blob = b"\n".join(messages)
    return await object_store.put_bytes(blob)
