"""Player: replays a recorded dataset deterministically (PHASE-01 §6.10.3). Advances a
`ReplayClock` and publishes events in `(known_time, event_id)` order into an isolated topic
namespace — this determinism is what makes replay = backtest (ARCHITECTURE §2, P3).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml
from stocksense_clock import ReplayClock
from stocksense_data_access import ObjectStoreClient
from stocksense_events import EventProducer

from stocksense_replay.isolation import isolated_topic


@dataclass(frozen=True)
class ManifestTopic:
    name: str
    raw_ref: str


@dataclass(frozen=True)
class Manifest:
    run_id: str
    period_start: datetime
    period_end: datetime
    topics: list[ManifestTopic]


def load_manifest(path: Path) -> Manifest:
    doc = yaml.safe_load(path.read_text())
    return Manifest(
        run_id=doc["run_id"],
        period_start=datetime.fromisoformat(doc["period_start"]),
        period_end=datetime.fromisoformat(doc["period_end"]),
        topics=[ManifestTopic(name=t["name"], raw_ref=t["raw_ref"]) for t in doc["topics"]],
    )


def dump_manifest(manifest: Manifest, path: Path) -> None:
    """The inverse of `load_manifest` — written by the session recorder (PHASE-02 §6.10)."""
    doc = {
        "run_id": manifest.run_id,
        "period_start": manifest.period_start.isoformat(),
        "period_end": manifest.period_end.isoformat(),
        "topics": [{"name": t.name, "raw_ref": t.raw_ref} for t in manifest.topics],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


async def _load_events(
    object_store: ObjectStoreClient, manifest: Manifest
) -> list[tuple[str, bytes, dict[str, object]]]:
    """Every recorded event across all of a manifest's topics, as
    `(topic, raw_line_bytes, envelope_dict)` triples, sorted by `(known_time, event_id)` — the
    order the player publishes them in.
    """
    events: list[tuple[str, bytes, dict[str, object]]] = []
    for topic in manifest.topics:
        blob = await object_store.get_bytes(topic.raw_ref)
        for line in blob.splitlines():
            if not line:
                continue
            events.append((topic.name, line, json.loads(line)))
    events.sort(key=lambda triple: (triple[2]["known_time"], triple[2]["event_id"]))
    return events


async def play(
    object_store: ObjectStoreClient, producer: EventProducer, clock: ReplayClock, manifest: Manifest
) -> int:
    """Publish every event in `manifest`, in `(known_time, event_id)` order, into
    `replay.{run_id}.{topic}` — advancing `clock` to each event's `known_time` first. Returns the
    number of events published.
    """
    events = await _load_events(object_store, manifest)
    for topic_name, raw_line, envelope_dict in events:
        known_time = datetime.fromisoformat(str(envelope_dict["known_time"]))
        clock.advance_to(known_time)
        symbol = envelope_dict.get("symbol")
        key = str(symbol).encode("utf-8") if symbol else None
        await producer.publish_raw(isolated_topic(manifest.run_id, topic_name), raw_line, key=key)
    return len(events)
