import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
from stocksense_push.relay import QuoteRelay
from stocksense_push.sessions import SessionRegistry

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def _relay(registry: SessionRegistry) -> QuoteRelay:
    redis = AsyncMock()
    clock = ReplayClock(START, holidays=frozenset())
    return QuoteRelay(redis, registry, clock, flush_interval_ms=250)


def test_handle_message_conflates_into_subscribed_sessions_buffer() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    registry.subscribe("s1", ["live:INFY"])
    relay = _relay(registry)

    relay._handle_message("live:INFY", json.dumps({"ltp": "100.5", "volume": "10"}))

    assert len(session.conflation) == 1


def test_handle_message_ignores_sessions_not_subscribed() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    relay = _relay(registry)

    relay._handle_message("live:INFY", json.dumps({"ltp": "100.5", "volume": "10"}))

    assert len(session.conflation) == 0


def test_handle_message_computes_chg_from_prev_close() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    registry.subscribe("s1", ["live:INFY"])
    relay = _relay(registry)

    relay._handle_message(
        "live:INFY", json.dumps({"ltp": "110.0", "volume": "10", "prev_close": "100.0"})
    )

    drained = session.conflation.drain()
    assert drained["live:INFY"]["chg"] == 10.0


def test_handle_message_defaults_chg_to_zero_without_prev_close() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    registry.subscribe("s1", ["live:INFY"])
    relay = _relay(registry)

    relay._handle_message("live:INFY", json.dumps({"ltp": "110.0", "volume": "10"}))

    drained = session.conflation.drain()
    assert drained["live:INFY"]["chg"] == 0.0


def test_handle_message_ignores_malformed_payload() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    registry.subscribe("s1", ["live:INFY"])
    relay = _relay(registry)

    relay._handle_message("live:INFY", "not json")

    assert len(session.conflation) == 0


def test_flush_once_sends_conflated_quote_with_assigned_seq() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        registry.subscribe("s1", ["live:INFY"])
        relay = _relay(registry)

        relay._handle_message("live:INFY", json.dumps({"ltp": "100.0", "volume": "10"}))
        relay._handle_message("live:INFY", json.dumps({"ltp": "101.0", "volume": "12"}))

        await relay.flush_once()

        session.sender.send_json.assert_awaited_once()
        (sent,) = session.sender.send_json.await_args.args
        assert sent["seq"] == 1
        assert sent["ltp"] == 101.0  # only the latest conflated update survives

    asyncio.run(run())


def test_flush_once_skips_sessions_without_a_sender() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        registry.subscribe("s1", ["live:INFY"])
        relay = _relay(registry)

        relay._handle_message("live:INFY", json.dumps({"ltp": "100.0", "volume": "10"}))

        await relay.flush_once()  # should not raise despite no sender

        assert len(session.conflation) == 1  # never drained since there's nowhere to send it

    asyncio.run(run())


def test_flush_once_skips_empty_buffers() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        relay = _relay(registry)

        await relay.flush_once()

        session.sender.send_json.assert_not_called()

    asyncio.run(run())


def test_start_and_stop_manage_background_tasks() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        relay = _relay(registry)

        class _NoOpPubSub:
            async def listen(self):
                return
                yield  # pragma: no cover - makes this an async generator; never reached

        @asynccontextmanager
        async def fake_psubscribe(*_patterns: str):
            yield _NoOpPubSub()

        relay._redis.psubscribe = fake_psubscribe

        await relay.start()
        assert relay._listen_task is not None
        assert relay._flush_task is not None

        await relay.stop()
        assert relay._listen_task is None
        assert relay._flush_task is None

    asyncio.run(run())
