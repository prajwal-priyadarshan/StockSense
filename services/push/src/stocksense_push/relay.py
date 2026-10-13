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

`flush_once` also observes `tick_to_push_latency_seconds` (PHASE-02 §6.11.1) from each message's
carried `recv_ts` — read, not popped, since the same `quote_fields` dict can be shared across every
session subscribed to a channel.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

from stocksense_clock import Clock
from stocksense_data_access import RedisClient
from stocksense_observability import counter, histogram

from stocksense_push.protocol import AlertMessage, QuoteMessage
from stocksense_push.sessions import SessionRegistry

_LIVE_PATTERN = "live:*"
_ALERTS_CHANNEL = "alerts"

logger = logging.getLogger(__name__)

quotes_relayed_total = counter(
    "push_quotes_relayed_total", "quote messages sent to WebSocket clients", ["symbol"]
)

alerts_relayed_total = counter(
    "push_alerts_relayed_total", "alert messages sent to WebSocket clients", ["rule_id"]
)

# PHASE-02 §6.11.1: recv_ts is stamped at the tick ingestor and carried through to the `live:`
# hash (stocksense_stream_engine.handlers); this is where it's finally consumed, as a server-side
# proxy for tick-to-screen latency (there's no way to measure the actual browser paint from here).
tick_to_push_latency_seconds = histogram(
    "tick_to_push_latency_seconds",
    "seconds from tick receipt at the ingestor to WebSocket flush at the push gateway",
)


def _build_quote_fields(symbol: str, fields: dict[str, str]) -> dict[str, object]:
    ltp = float(fields["ltp"])
    prev_close = fields.get("prev_close")
    chg = ((ltp - float(prev_close)) / float(prev_close) * 100) if prev_close else 0.0
    quote_fields: dict[str, object] = {
        "symbol": symbol,
        "ltp": ltp,
        "chg": chg,
        "vol": int(float(fields.get("volume", 0))),
    }
    if "recv_ts" in fields:
        # Not a `QuoteMessage` field — popped back off in `flush_once` before building the
        # message, once it's served its purpose of measuring latency at flush time.
        quote_fields["recv_ts"] = fields["recv_ts"]
    return quote_fields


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
        now_dt = self._clock.now()
        now = now_dt.isoformat()
        for session in self._registry.all_sessions():
            if session.sender is None:
                continue
            for quote_fields in session.conflation.drain().values():
                # `quote_fields` may be the same dict instance shared across every session
                # subscribed to this channel (`_handle_message` builds it once per update) — read
                # `recv_ts`, never pop it, so flushing one session's buffer can't blind another's.
                recv_ts = quote_fields.get("recv_ts")
                if recv_ts is not None:
                    self._observe_latency(now_dt, recv_ts)
                message_fields = {k: v for k, v in quote_fields.items() if k != "recv_ts"}
                message = QuoteMessage(seq=session.next_seq(), ts=now, **message_fields)
                await session.sender.send_json(message.model_dump())
                quotes_relayed_total.labels(symbol=message.symbol).inc()

    @staticmethod
    def _observe_latency(now_dt: datetime, recv_ts: object) -> None:
        latency = (now_dt - datetime.fromisoformat(str(recv_ts))).total_seconds()
        if latency >= 0:
            tick_to_push_latency_seconds.observe(latency)


class AlertRelay:
    """`alerts` Redis pub/sub -> WebSocket (PHASE-06 §16 2026-10-13). Unlike quotes, a fired alert
    is already rate-limited upstream by the Sentinel's per-rule cooldown, so it is relayed as soon
    as it arrives rather than conflated and flushed on a timer."""

    def __init__(self, redis: RedisClient, registry: SessionRegistry, clock: Clock) -> None:
        self._redis = redis
        self._registry = registry
        self._clock = clock
        self._listen_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._listen_task = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        if self._listen_task is not None:
            self._listen_task.cancel()
        self._listen_task = None

    async def _listen(self) -> None:
        async with self._redis.subscribe(_ALERTS_CHANNEL) as pubsub:
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                await self._handle_message(message["data"])

    async def _handle_message(self, data: str) -> None:
        try:
            payload = json.loads(data)
            alert_id = str(payload["alert_id"])
            rule_id = str(payload["rule_id"])
            subject = str(payload["subject"])
            severity = str(payload["severity"])
            value = float(payload["value"])
            fired_at = str(payload["fired_at"])
            causes = [str(c) for c in payload.get("causes", [])]
        except (TypeError, ValueError, KeyError):
            logger.warning("push_relay_invalid_alert")
            return
        now = self._clock.now().isoformat()
        for session in self._registry.sessions_subscribed_to(_ALERTS_CHANNEL):
            if session.sender is None:
                continue
            message = AlertMessage(
                seq=session.next_seq(),
                ts=now,
                alert_id=alert_id,
                rule_id=rule_id,
                subject=subject,
                severity=severity,
                value=value,
                fired_at=fired_at,
                causes=causes,
            )
            await session.sender.send_json(message.model_dump())
            alerts_relayed_total.labels(rule_id=rule_id).inc()
