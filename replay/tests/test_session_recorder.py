import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from stocksense_replay import session_recorder
from stocksense_replay.player import Manifest, ManifestTopic

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeObjectStore:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}
        self._next_id = 0

    async def put_bytes(self, data: bytes) -> str:
        self._next_id += 1
        ref = f"ref-{self._next_id}"
        self.blobs[ref] = data
        return ref


class _FakeConsumer:
    """Yields canned messages for its topic, then blocks past any reasonable test deadline so
    `_consume_until`'s `asyncio.wait_for` times out and recording stops — standing in for a real
    `AIOKafkaConsumer` against a quiet topic."""

    messages_by_topic: dict[str, list[bytes]] = {}
    started: list[str] = []
    stopped: list[str] = []

    def __init__(self, topic: str, **_kwargs: object) -> None:
        self._topic = topic
        self._queue = list(_FakeConsumer.messages_by_topic.get(topic, []))

    async def start(self) -> None:
        _FakeConsumer.started.append(self._topic)

    async def stop(self) -> None:
        _FakeConsumer.stopped.append(self._topic)

    async def getone(self) -> SimpleNamespace:
        if self._queue:
            return SimpleNamespace(value=self._queue.pop(0))
        await asyncio.sleep(10)  # never resolves before the test's short deadline
        raise AssertionError("unreachable")  # pragma: no cover


@pytest.fixture(autouse=True)
def _patch_consumer(monkeypatch: pytest.MonkeyPatch) -> None:
    _FakeConsumer.messages_by_topic = {}
    _FakeConsumer.started = []
    _FakeConsumer.stopped = []
    monkeypatch.setattr(session_recorder, "AIOKafkaConsumer", _FakeConsumer)


def test_record_session_builds_a_manifest_from_every_topic() -> None:
    async def run() -> None:
        _FakeConsumer.messages_by_topic = {
            "market.ticks": [b'{"a":1}', b'{"a":2}'],
            "market.bars.1m": [b'{"b":1}'],
        }
        object_store = _FakeObjectStore()
        period_start = START
        period_end = datetime.now(UTC) + timedelta(milliseconds=50)

        manifest = await session_recorder.record_session(
            object_store,  # type: ignore[arg-type]
            "localhost:9092",
            "2026-09-23",
            period_start,
            period_end,
            topics=("market.ticks", "market.bars.1m"),
        )

        assert manifest == Manifest(
            run_id="2026-09-23",
            period_start=period_start,
            period_end=period_end,
            topics=[
                ManifestTopic(name="market.ticks", raw_ref="ref-1"),
                ManifestTopic(name="market.bars.1m", raw_ref="ref-2"),
            ],
        )
        assert object_store.blobs["ref-1"] == b'{"a":1}\n{"a":2}'
        assert object_store.blobs["ref-2"] == b'{"b":1}'
        assert set(_FakeConsumer.started) == {"market.ticks", "market.bars.1m"}
        assert set(_FakeConsumer.stopped) == {"market.ticks", "market.bars.1m"}

    asyncio.run(run())


def test_record_session_records_an_empty_blob_for_a_silent_topic() -> None:
    async def run() -> None:
        object_store = _FakeObjectStore()
        period_end = datetime.now(UTC) + timedelta(milliseconds=20)

        manifest = await session_recorder.record_session(
            object_store,  # type: ignore[arg-type]
            "localhost:9092",
            "run-silent",
            START,
            period_end,
            topics=("market.signals",),
        )

        assert object_store.blobs[manifest.topics[0].raw_ref] == b""

    asyncio.run(run())
