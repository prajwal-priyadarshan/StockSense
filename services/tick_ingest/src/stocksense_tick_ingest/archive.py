"""Raw tick archive: batches ticks and periodically flushes them to the object store
(PHASE-02 §6.4.6). Optional — only needed for tick-level replay/audit beyond the derived bars.

Batches as JSON Lines rather than Parquet for now: at T2 (Nifty 50) v1 volumes, the storage/read
efficiency Parquet buys isn't worth the added dependency (pyarrow) yet — swap the encoding here
if tick volume ever makes that worthwhile.
"""

from __future__ import annotations

import json
from typing import Any

from stocksense_data_access import ObjectStoreClient


class TickArchive:
    def __init__(self, object_store: ObjectStoreClient, batch_size: int = 1000) -> None:
        self._object_store = object_store
        self._batch_size = batch_size
        self._buffer: list[bytes] = []

    def add(self, tick: dict[str, Any]) -> None:
        self._buffer.append(json.dumps(tick, default=str).encode("utf-8"))

    @property
    def should_flush(self) -> bool:
        return len(self._buffer) >= self._batch_size

    async def flush(self) -> str | None:
        """Write the buffered ticks as one JSONL blob and clear the buffer.

        Returns the blob's `raw_ref`, or None if there was nothing to flush.
        """
        if not self._buffer:
            return None
        blob = b"\n".join(self._buffer)
        self._buffer = []
        return await self._object_store.put_bytes(blob)
