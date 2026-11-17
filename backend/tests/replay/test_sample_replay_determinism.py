"""End-to-end replay determinism (PHASE-01 §6.10, acceptance criterion: "Replaying the sample
dataset twice produces identical ledger outputs").

Runs the player twice against the SAME recorded fixture bytes and asserts byte-identical
published output, in the same order - the deterministic core guarantee that, combined with a
deterministic consumer (packages/events `EventConsumer` + a pure handler), gives identical
ledger rows. This environment has no live Redpanda/Postgres to record/replay against for real, so
the fixture stands in for a recorded dataset; a live-infra version of this same check belongs in
`tests/integration`, gated on Docker being available.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
from stocksense_replay import LedgerRow, diff_runs
from stocksense_replay.player import Manifest, ManifestTopic, play
from stocksense_schemas import SampleCreatedPayload, build_envelope

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeObjectStore:
    def __init__(self, blobs: dict[str, bytes]) -> None:
        self._blobs = blobs

    async def get_bytes(self, raw_ref: str) -> bytes:
        return self._blobs[raw_ref]


def _recorded_fixture_blob() -> bytes:
    """A small, fixed "recording" - built once, replayed unchanged by every run below (recording
    happens once; a manifest's raw_ref always points at the same immutable object-store blob)."""
    lines = []
    for message, second, symbol in [
        ("first", 1, "INFY"),
        ("second", 5, "TCS"),
        ("third", 2, None),
    ]:
        envelope = build_envelope(
            SampleCreatedPayload(message=message),
            producer="fixture@0.1.0",
            known_time=START.replace(second=second),
            symbol=symbol,
        )
        lines.append(envelope.model_dump_json().encode("utf-8"))
    return b"\n".join(lines) + b"\n"


async def _run_replay(run_id: str, blob: bytes) -> list[LedgerRow]:
    object_store = _FakeObjectStore({"ref-created": blob})
    manifest = Manifest(
        run_id=run_id,
        period_start=START,
        period_end=START.replace(second=10),
        topics=[ManifestTopic(name="sample.created", raw_ref="ref-created")],
    )
    producer = AsyncMock()
    clock = ReplayClock(START, holidays=frozenset())

    await play(object_store, producer, clock, manifest)  # type: ignore[arg-type]

    rows = []
    for call in producer.publish_raw.await_args_list:
        raw_value: bytes = call.args[1]
        envelope_dict = json.loads(raw_value)
        rows.append(
            LedgerRow(
                event_id=envelope_dict["event_id"],
                event_type=envelope_dict["event_type"],
                symbol=envelope_dict["symbol"],
                known_time=envelope_dict["known_time"],
                payload=envelope_dict["payload"],
            )
        )
    return rows


def test_replaying_the_sample_dataset_twice_produces_identical_ledger_outputs() -> None:
    blob = _recorded_fixture_blob()

    async def run() -> tuple[list[LedgerRow], list[LedgerRow]]:
        run_a = await _run_replay("run_a", blob)
        run_b = await _run_replay("run_b", blob)
        return run_a, run_b

    run_a, run_b = asyncio.run(run())

    assert len(run_a) == 3
    differences = diff_runs(run_a, run_b)
    assert differences == []


def test_replay_publishes_in_known_time_order_regardless_of_recorded_order() -> None:
    blob = _recorded_fixture_blob()  # recorded arrival order != known_time order (see fixture)
    rows = asyncio.run(_run_replay("order_check", blob))
    known_times = [row.known_time for row in rows]
    assert known_times == sorted(known_times)
