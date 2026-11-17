"""Dead-letter publishing (PHASE-01 §6.6.2): a poison or unprocessable message goes to
`{topic}.dlq` with error context, rather than blocking the partition or being silently dropped.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime

from aiokafka import AIOKafkaProducer


class DlqPublisher:
    def __init__(self, producer: AIOKafkaProducer) -> None:
        self._producer = producer

    async def send(
        self, source_topic: str, raw_value: bytes, *, reason: str, failed_at: datetime
    ) -> None:
        record = {
            "source_topic": source_topic,
            "reason": reason,
            "failed_at": failed_at.isoformat(),
            "raw_base64": base64.b64encode(raw_value).decode("ascii"),
        }
        await self._producer.send_and_wait(
            f"{source_topic}.dlq", value=json.dumps(record).encode("utf-8")
        )
