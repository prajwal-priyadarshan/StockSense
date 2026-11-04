"""Angel One SmartAPI WebSocket 2.0 tick feed behind `TickFeed`.

`SmartWebSocketV2.connect()` blocks in its own `run_forever` loop and delivers parsed messages via
callbacks on that thread, so this runs it on a daemon thread and bridges ticks into an
`asyncio.Queue` (same pattern as the Kite `ConnectionManager`). Subscribes in QUOTE mode (LTP +
day volume; no depth) on the NSE cash segment only.

Subscriptions requested before the socket opens are remembered and sent on open, so callers need
not wait for a connection. **Not yet connected to a live Angel One feed** — see
`docs/research/angel-one.md`.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from stocksense_observability import get_logger

from stocksense_market_data.angelone.mapping import NSE_CM_EXCHANGE_TYPE, tick_to_canonical
from stocksense_market_data.angelone.session import AngelOneSession

logger = get_logger(__name__)

QUOTE_MODE = 2
CORRELATION_ID = "stocksense"  # Angel requires a 10-character alphanumeric id
MAX_INSTRUMENTS_PER_CONNECTION = 1000  # docs/research/angel-one.md

WebSocketFactory = Callable[[AngelOneSession], Any]


def _default_websocket_factory(session: AngelOneSession) -> Any:
    from SmartApi.smartWebSocketV2 import SmartWebSocketV2

    class _ReconnectSafeSocket(SmartWebSocketV2):  # type: ignore[misc]  # SDK ships untyped
        # websocket-client calls on_close(ws, status, reason), but the SDK's own _on_close takes
        # only ws. That TypeError aborts the SDK's close path before its reconnect logic runs.
        def _on_close(self, wsapp: Any, *args: Any) -> None:  # noqa: ARG002
            self.on_close(wsapp)

    socket = _ReconnectSafeSocket(
        session.auth_token, session.api_key, session.client_code, session.feed_token
    )
    socket.ROOT_URI = session.ws_root  # the SDK hardcodes the official host as a class constant
    return socket


class AngelOneFeed:
    def __init__(
        self,
        session: AngelOneSession,
        *,
        websocket_factory: WebSocketFactory = _default_websocket_factory,
    ) -> None:
        self._session = session
        self._websocket_factory = websocket_factory
        self._sws: Any = None
        self._queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._status = "down"
        self._desired: set[int] = set()
        self._lock = threading.Lock()

    @property
    def status(self) -> str:
        return self._status

    def start(self) -> None:
        """Start the socket thread. Call once from inside the running event loop."""
        self._loop = asyncio.get_running_loop()
        self._sws = self._websocket_factory(self._session)
        self._sws.on_open = self._on_open
        self._sws.on_data = self._on_data
        self._sws.on_error = self._on_error
        self._sws.on_close = self._on_close
        self._thread = threading.Thread(target=self._run, name="angelone-feed", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._status = "down"
        if self._sws is not None:
            self._sws.close_connection()

    def subscribe(self, instrument_tokens: list[int]) -> None:
        with self._lock:
            desired = self._desired | set(instrument_tokens)
            if len(desired) > MAX_INSTRUMENTS_PER_CONNECTION:
                raise ValueError(
                    f"Angel One allows {MAX_INSTRUMENTS_PER_CONNECTION} instruments per "
                    f"connection; {len(desired)} requested"
                )
            new_tokens = sorted(desired - self._desired)
            self._desired = desired
        if new_tokens and self._status == "connected":
            self._send(self._sws.subscribe, new_tokens)

    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        with self._lock:
            removed = sorted(self._desired & set(instrument_tokens))
            self._desired -= set(instrument_tokens)
        if removed and self._status == "connected":
            self._send(self._sws.unsubscribe, removed)

    async def ticks(self) -> AsyncIterator[list[dict[str, Any]]]:
        while True:
            yield await self._queue.get()

    def _send(self, method: Callable[..., Any], tokens: list[int]) -> None:
        method(
            CORRELATION_ID,
            QUOTE_MODE,
            [{"exchangeType": NSE_CM_EXCHANGE_TYPE, "tokens": [str(t) for t in tokens]}],
        )

    def _run(self) -> None:
        try:
            self._sws.connect()
        except Exception:
            logger.exception("angelone_feed_crashed")
        finally:
            self._status = "down"

    def _on_open(self, wsapp: Any) -> None:  # noqa: ARG002
        self._status = "connected"
        with self._lock:
            tokens = sorted(self._desired)
        if tokens:
            self._send(self._sws.subscribe, tokens)

    def _on_data(self, wsapp: Any, message: Any) -> None:  # noqa: ARG002
        tick = tick_to_canonical(message)
        if tick is None or self._loop is None:
            return
        self._status = "connected"
        with contextlib.suppress(RuntimeError):  # event loop already closed during shutdown
            self._loop.call_soon_threadsafe(self._queue.put_nowait, [tick])

    def _on_error(self, *args: Any) -> None:
        logger.warning("angelone_feed_error", extra={"detail": [str(a) for a in args]})
        self._status = "degraded"

    def _on_close(self, wsapp: Any) -> None:  # noqa: ARG002
        self._status = "down"
