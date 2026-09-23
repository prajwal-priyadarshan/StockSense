import asyncio
import base64
import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from stocksense_events import DlqPublisher


def test_send_publishes_to_dot_dlq_topic_with_error_context() -> None:
    async def run() -> None:
        producer = AsyncMock()
        dlq = DlqPublisher(producer)
        failed_at = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)

        await dlq.send("sample.created", b"raw-bytes", reason="boom", failed_at=failed_at)

        producer.send_and_wait.assert_awaited_once()
        args, _kwargs = producer.send_and_wait.await_args
        assert args[0] == "sample.created.dlq"
        record = json.loads(_kwargs["value"] if "value" in _kwargs else args[1])
        assert record["source_topic"] == "sample.created"
        assert record["reason"] == "boom"
        assert record["failed_at"] == failed_at.isoformat()
        assert base64.b64decode(record["raw_base64"]) == b"raw-bytes"

    asyncio.run(run())
