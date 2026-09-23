import asyncio
import json
from unittest.mock import AsyncMock

from stocksense_tick_ingest.archive import TickArchive


def test_add_does_not_flush_below_batch_size() -> None:
    archive = TickArchive(AsyncMock(), batch_size=5)
    archive.add({"a": 1})
    assert archive.should_flush is False


def test_should_flush_once_batch_size_reached() -> None:
    archive = TickArchive(AsyncMock(), batch_size=2)
    archive.add({"a": 1})
    archive.add({"a": 2})
    assert archive.should_flush is True


def test_flush_writes_jsonl_blob_and_clears_buffer() -> None:
    async def run() -> None:
        object_store = AsyncMock()
        object_store.put_bytes.return_value = "some-ref"
        archive = TickArchive(object_store, batch_size=2)
        archive.add({"a": 1})
        archive.add({"a": 2})

        ref = await archive.flush()

        assert ref == "some-ref"
        blob = object_store.put_bytes.await_args.args[0]
        lines = blob.decode("utf-8").split("\n")
        assert [json.loads(line) for line in lines] == [{"a": 1}, {"a": 2}]
        assert archive.should_flush is False

    asyncio.run(run())


def test_flush_with_empty_buffer_returns_none_and_does_not_call_object_store() -> None:
    async def run() -> None:
        object_store = AsyncMock()
        archive = TickArchive(object_store)
        assert await archive.flush() is None
        object_store.put_bytes.assert_not_called()

    asyncio.run(run())


def test_add_serializes_non_json_native_values_via_default_str() -> None:
    from datetime import UTC, datetime

    archive = TickArchive(AsyncMock(), batch_size=1)
    archive.add({"ts": datetime(2026, 9, 23, tzinfo=UTC)})
    assert archive.should_flush is True
