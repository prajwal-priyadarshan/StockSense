"""Push gateway relay: `live:{symbol}` Redis pub/sub -> per-session conflation -> WebSocket flush
(PHASE-02 §6.7.2-§6.7.3).

Two loops: `_listen` subscribes to `live:*` and drops each update into every subscribed session's
`ConflationBuffer` (channel `live:{symbol}` matches the client's own subscription channel name 1:1
— no translation needed); `_flush_loop` wakes up every `flush_interval_ms` and sends whatever
survived conflation, assigning each session's `seq` at send time (not at buffer time, since several
updates can conflate into a single flush). Buffer *overflow* is structurally impossible by
construction — a `ConflationBuffer` never holds more than one pending message per channel — so the
only `resync_required` case implemented here is a reconnect: `PushConnectionHandler` sends it
immediately when a client subscribes with a `last_seq`, since a new session always starts its own
`seq` back at zero and can't honestly claim continuity with whatever the client remembers from a
previous connection.
"""

from __future__ import annotations

import asyncio
import json
import logging

from stocksense_clock import Clock
from stocksense_data_access import RedisClient
from stocksense_observability import counter

from stocksense_push.protocol import QuoteMessage
from stocksense_push.sessions import SessionRegistry

_LIVE_PATTERN = "live:*"

logger = logging.getLogger(__name__)

quotes_relayed_total = counter(
    "push_quotes_relayed_total", "quote messages sent to WebSocket clients", ["symbol"]
)


def _build_quote_fields(symbol: str, fields: dict[str, str]) -> dict[str, object]:
    ltp = float(fields["ltp"])
    prev_close = fields.get("prev_close")
    chg = ((ltp - float(prev_close)) / float(prev_close) * 100) if prev_close else 0.0
    return {
        "symbol": symbol,
        "ltp": ltp,
        "chg": chg,
        "vol": int(float(fields.get("volume", 0))),
    }


class QuoteRelay:
    def __init__(
        self,
        redis: RedisClient,
        registry: SessionRegistry,
        clock: Clock,
        flush_interval_ms: int,
    ) -> None:
        self._redis = redis
        self._registry = registry
        self._clock = clock
        self._flush_interval = flush_interval_ms / 1000
        self._listen_task: asyncio.Task[None] | None = None
        self._flush_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._listen_task = asyncio.create_task(self._listen())
        self._flush_task = asyncio.create_task(self._flush_loop())

    async def stop(self) -> None:
        for task in (self._listen_task, self._flush_task):
            if task is not None:
                task.cancel()
        self._listen_task = None
        self._flush_task = None

    async def _listen(self) -> None:
        async with self._redis.psubscribe(_LIVE_PATTERN) as pubsub:
            async for message in pubsub.listen():
                if message.get("type") != "pmessage":
                    continue
                self._handle_message(message["channel"], message["data"])

    def _handle_message(self, channel: str, data: str) -> None:
        symbol = channel.split(":", 1)[1]
        try:
            fields = json.loads(data)
            quote_fields = _build_quote_fields(symbol, fields)
        except (TypeError, ValueError, KeyError):
            logger.warning("push_relay_invalid_message", extra={"channel": channel})
            return
        for session in self._registry.sessions_subscribed_to(channel):
            session.conflation.update(channel, quote_fields)

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(self._flush_interval)
            await self.flush_once()

    async def flush_once(self) -> None:
        now = self._clock.now().isoformat()
        for session in self._registry.all_sessions():
            if session.sender is None:
                continue
            for quote_fields in session.conflation.drain().values():
                message = QuoteMessage(seq=session.next_seq(), ts=now, **quote_fields)
                await session.sender.send_json(message.model_dump())
                quotes_relayed_total.labels(symbol=message.symbol).inc()
