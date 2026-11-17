import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
from stocksense_push.relay import AlertRelay, QuoteRelay, tick_to_push_latency_seconds
from stocksense_push.sessions import SessionRegistry

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def _latency_observation_count() -> float:
    """Total observation count across all buckets — `Histogram._buckets` entries are
    per-bucket, not cumulative, so summing them (rather than reading any single bucket) is the
    only way to get the total without going through `collect()`'s string-labelled samples."""
    return sum(bucket.get() for bucket in tick_to_push_latency_seconds._buckets)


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


def test_flush_once_observes_tick_to_push_latency_and_strips_recv_ts_from_message() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        registry.subscribe("s1", ["live:INFY"])
        relay = _relay(registry)

        recv_ts = (START - timedelta(seconds=2)).isoformat()
        relay._handle_message(
            "live:INFY", json.dumps({"ltp": "100.0", "volume": "10", "recv_ts": recv_ts})
        )

        sum_before = tick_to_push_latency_seconds._sum.get()
        await relay.flush_once()

        assert tick_to_push_latency_seconds._sum.get() - sum_before == 2.0
        (sent,) = session.sender.send_json.await_args.args
        assert "recv_ts" not in sent

    asyncio.run(run())


def test_flush_once_ignores_recv_ts_from_the_future() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        registry.subscribe("s1", ["live:INFY"])
        relay = _relay(registry)

        recv_ts = (START + timedelta(seconds=5)).isoformat()  # clock skew, not real latency
        relay._handle_message(
            "live:INFY", json.dumps({"ltp": "100.0", "volume": "10", "recv_ts": recv_ts})
        )

        count_before = _latency_observation_count()
        await relay.flush_once()

        assert _latency_observation_count() == count_before

    asyncio.run(run())


def test_flush_once_shares_one_quote_fields_dict_across_subscribed_sessions() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        s1 = registry.create("s1")
        s1.sender = AsyncMock()
        s2 = registry.create("s2")
        s2.sender = AsyncMock()
        registry.subscribe("s1", ["live:INFY"])
        registry.subscribe("s2", ["live:INFY"])
        relay = _relay(registry)

        recv_ts = (START - timedelta(seconds=1)).isoformat()
        relay._handle_message(
            "live:INFY", json.dumps({"ltp": "100.0", "volume": "10", "recv_ts": recv_ts})
        )

        count_before = _latency_observation_count()
        await relay.flush_once()

        # Both sessions' flushes observed latency from the shared dict — neither's `.get()` read
        # blinded the other, the way a `.pop()` would have.
        assert _latency_observation_count() - count_before == 2
        for session in (s1, s2):
            (sent,) = session.sender.send_json.await_args.args
            assert "recv_ts" not in sent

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


def _alert_relay(registry: SessionRegistry) -> AlertRelay:
    redis = AsyncMock()
    clock = ReplayClock(START, holidays=frozenset())
    return AlertRelay(redis, registry, clock)


_ALERT_PAYLOAD = json.dumps(
    {
        "alert_id": "a1",
        "rule_id": "derate-40",
        "subject": "INFY",
        "severity": "warning",
        "value": 0.55,
        "fired_at": "2026-10-06T10:00:00+00:00",
        "causes": ["belief:INFY:5:2026-10-06"],
    }
)


def test_alert_relay_sends_to_subscribed_sessions_immediately() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        registry.subscribe("s1", ["alerts"])
        relay = _alert_relay(registry)

        await relay._handle_message(_ALERT_PAYLOAD)

        session.sender.send_json.assert_awaited_once()
        (sent,) = session.sender.send_json.await_args.args
        assert sent["type"] == "alert"
        assert sent["alert_id"] == "a1"
        assert sent["seq"] == 1
        assert sent["causes"] == ["belief:INFY:5:2026-10-06"]

    asyncio.run(run())


def test_alert_relay_ignores_sessions_not_subscribed_to_alerts() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        relay = _alert_relay(registry)

        await relay._handle_message(_ALERT_PAYLOAD)

        session.sender.send_json.assert_not_called()

    asyncio.run(run())


def test_alert_relay_ignores_malformed_payload() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        registry.subscribe("s1", ["alerts"])
        relay = _alert_relay(registry)

        await relay._handle_message("not json")

        session.sender.send_json.assert_not_called()

    asyncio.run(run())


def test_alert_relay_start_and_stop_manage_the_listen_task() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        relay = _alert_relay(registry)

        class _NoOpPubSub:
            async def listen(self):
                return
                yield  # pragma: no cover - makes this an async generator; never reached

        @asynccontextmanager
        async def fake_subscribe(*_channels: str):
            yield _NoOpPubSub()

        relay._redis.subscribe = fake_subscribe

        await relay.start()
        assert relay._listen_task is not None

        await relay.stop()
        assert relay._listen_task is None

    asyncio.run(run())
