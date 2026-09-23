"""KiteTicker WebSocket connection manager (PHASE-02 §6.4.1).

`KiteTicker` runs its own reactor thread and delivers ticks via synchronous callbacks; this
bridges those callbacks into an `asyncio.Queue` so the rest of the ingestor stays async.

**Unverified against a live feed** in this build (no broker account available) — the connection
lifecycle and callback names match pykiteconnect's documented API
(kite.trade/docs/connect/v3/websocket/), but this has never actually connected to KiteTicker.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from kiteconnect import KiteTicker

FeedStatus = str  # "connected" | "degraded" | "down"


class ConnectionManager:
    def __init__(self, api_key: str, access_token: str) -> None:
        self._ticker = KiteTicker(api_key, access_token)
        self._queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._status: FeedStatus = "down"

        self._ticker.on_ticks = self._on_ticks
        self._ticker.on_connect = self._on_connect
        self._ticker.on_close = self._on_close
        self._ticker.on_reconnect = self._on_reconnect
        self._ticker.on_noreconnect = self._on_noreconnect

    def _on_ticks(self, ws: Any, ticks: list[dict[str, Any]]) -> None:  # noqa: ARG002
        assert self._loop is not None, "start() must run inside the event loop that owns this"
        self._loop.call_soon_threadsafe(self._queue.put_nowait, ticks)

    def _on_connect(self, ws: Any, response: Any) -> None:  # noqa: ARG002
        self._status = "connected"

    def _on_close(self, ws: Any, code: int, reason: str) -> None:  # noqa: ARG002
        self._status = "down"

    def _on_reconnect(self, ws: Any, attempts_count: int) -> None:  # noqa: ARG002
        self._status = "degraded"

    def _on_noreconnect(self, ws: Any) -> None:  # noqa: ARG002
        self._status = "down"

    @property
    def status(self) -> FeedStatus:
        return self._status

    def start(self) -> None:
        """Start the ticker's own reactor thread. Call once from the running event loop."""
        self._loop = asyncio.get_event_loop()
        self._ticker.connect(threaded=True)

    def stop(self) -> None:
        self._ticker.close()

    def subscribe(self, instrument_tokens: list[int]) -> None:
        self._ticker.subscribe(instrument_tokens)
        self._ticker.set_mode(self._ticker.MODE_QUOTE, instrument_tokens)

    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        self._ticker.unsubscribe(instrument_tokens)

    async def ticks(self) -> AsyncIterator[list[dict[str, Any]]]:
        """Yield each batch of ticks as KiteTicker delivers them."""
        while True:
            yield await self._queue.get()
