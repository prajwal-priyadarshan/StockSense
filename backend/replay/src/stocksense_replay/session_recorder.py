"""Session recorder (PHASE-02 §6.10): records every trading day's `market.ticks`,
`market.bars.*` and `market.signals` topics from the normal session open to close into dated
JSONL blobs with a manifest — these become Phase 03's replay datasets.

This is deliberately *not* `recorder.record_topic` (PHASE-01's idle-timeout fixture recorder): a
real session can go well past any reasonable idle timeout between ticks for a quiet instrument
without the session being "done", so recording has to run for a fixed wall-clock window instead of
stopping when the stream goes quiet.

Entry point: `backend/scripts/record_session`, meant to be invoked once per calendar day (e.g. by
cron shortly before market open) — this module has no scheduling of its own.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from aiokafka import AIOKafkaConsumer
from stocksense_data_access import ObjectStoreClient

from stocksense_replay.player import Manifest, ManifestTopic

SESSION_TOPICS: tuple[str, ...] = (
    "market.ticks",
    "market.bars.1s",
    "market.bars.1m",
    "market.signals",
)


async def _consume_until(
    brokers: str, topic: str, group_id: str, deadline_utc: datetime
) -> list[bytes]:
    """Every raw message on `topic` from now until `deadline_utc` (wall-clock, not idle-based)."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=brokers,
        group_id=group_id,
        auto_offset_reset="latest",
        enable_auto_commit=False,
    )
    await consumer.start()
    messages: list[bytes] = []
    try:
        while True:
            remaining = (deadline_utc - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                break
            try:
                record = await asyncio.wait_for(consumer.getone(), timeout=remaining)
            except TimeoutError:
                break
            messages.append(record.value)
    finally:
        await consumer.stop()
    return messages


async def record_session(
    object_store: ObjectStoreClient,
    brokers: str,
    run_id: str,
    period_start: datetime,
    period_end: datetime,
    topics: tuple[str, ...] = SESSION_TOPICS,
) -> Manifest:
    """Record every `topics` entry concurrently until `period_end`, upload each to the object
    store, and return the manifest (write it with `player.dump_manifest`).

    Each topic gets its own consumer group (`session-recorder-{run_id}-{topic}`) so re-running
    a partial/failed recording for the same `run_id` re-reads from the start of that topic rather
    than resuming wherever a prior attempt's consumer group left off.
    """
    results = await asyncio.gather(
        *(
            _consume_until(brokers, topic, f"session-recorder-{run_id}-{topic}", period_end)
            for topic in topics
        )
    )
    manifest_topics: list[ManifestTopic] = []
    for topic, messages in zip(topics, results, strict=True):
        raw_ref = await object_store.put_bytes(b"\n".join(messages))
        manifest_topics.append(ManifestTopic(name=topic, raw_ref=raw_ref))
    return Manifest(
        run_id=run_id, period_start=period_start, period_end=period_end, topics=manifest_topics
    )
