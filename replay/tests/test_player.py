import asyncio
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
from stocksense_replay.player import Manifest, ManifestTopic, dump_manifest, load_manifest, play
from stocksense_schemas import SampleCreatedPayload, build_envelope

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeObjectStore:
    def __init__(self, blobs: dict[str, bytes]) -> None:
        self._blobs = blobs

    async def get_bytes(self, raw_ref: str) -> bytes:
        return self._blobs[raw_ref]


def _envelope_line(message: str, known_time: datetime, symbol: str | None = None) -> bytes:
    envelope = build_envelope(
        SampleCreatedPayload(message=message),
        producer="test@0.1.0",
        known_time=known_time,
        symbol=symbol,
    )
    return envelope.model_dump_json().encode("utf-8")


def test_play_publishes_in_known_time_order_to_isolated_topic() -> None:
    async def run() -> None:
        line_late = _envelope_line("second", START.replace(second=10))
        line_early = _envelope_line("first", START.replace(second=1))
        # Recorded out of order on purpose - the player must sort by known_time before publishing.
        blob = line_late + b"\n" + line_early + b"\n"

        object_store = _FakeObjectStore({"ref-created": blob})
        manifest = Manifest(
            run_id="testrun",
            period_start=START,
            period_end=START.replace(second=20),
            topics=[ManifestTopic(name="sample.created", raw_ref="ref-created")],
        )
        producer = AsyncMock()
        clock = ReplayClock(START, holidays=frozenset())

        count = await play(object_store, producer, clock, manifest)  # type: ignore[arg-type]

        assert count == 2
        assert producer.publish_raw.await_count == 2
        first_call, second_call = producer.publish_raw.await_args_list
        assert first_call.args[0] == "replay.testrun.sample.created"
        assert first_call.args[1] == line_early
        assert second_call.args[1] == line_late
        # Clock must have advanced to the later event's known_time.
        assert clock.now() == START.replace(second=10)

    asyncio.run(run())


def test_play_uses_symbol_as_partition_key_when_present() -> None:
    async def run() -> None:
        line = _envelope_line("hi", START, symbol="infy")
        object_store = _FakeObjectStore({"ref-created": line + b"\n"})
        manifest = Manifest(
            run_id="testrun",
            period_start=START,
            period_end=START,
            topics=[ManifestTopic(name="sample.created", raw_ref="ref-created")],
        )
        producer = AsyncMock()
        clock = ReplayClock(START, holidays=frozenset())

        await play(object_store, producer, clock, manifest)  # type: ignore[arg-type]

        call = producer.publish_raw.await_args
        assert call.kwargs["key"] == b"INFY"

    asyncio.run(run())


def test_load_manifest_parses_yaml(tmp_path: Path) -> None:
    manifest_path = tmp_path / "sample.yaml"
    manifest_path.write_text(
        """
run_id: sample
period_start: "2026-09-23T04:00:00+00:00"
period_end: "2026-09-23T04:05:00+00:00"
topics:
  - name: sample.created
    raw_ref: "abc123"
"""
    )
    manifest = load_manifest(manifest_path)
    assert manifest.run_id == "sample"
    assert manifest.topics == [ManifestTopic(name="sample.created", raw_ref="abc123")]


def test_dump_manifest_round_trips_through_load_manifest(tmp_path: Path) -> None:
    manifest = Manifest(
        run_id="2026-09-23",
        period_start=START,
        period_end=START.replace(hour=10),
        topics=[ManifestTopic(name="market.ticks", raw_ref="ref-1")],
    )
    path = tmp_path / "sessions" / "2026-09-23.yaml"

    dump_manifest(manifest, path)

    assert load_manifest(path) == manifest
