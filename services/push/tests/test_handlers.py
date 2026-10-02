import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
from stocksense_push.handlers import PushConnectionHandler, symbols_from_channels
from stocksense_push.sessions import SessionRegistry

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def _clock() -> ReplayClock:
    return ReplayClock(START, holidays=frozenset())


def test_symbols_from_channels_extracts_live_symbols() -> None:
    assert symbols_from_channels(["live:INFY", "screener:*", "live:TCS"]) == ["INFY", "TCS"]


def test_symbols_from_channels_empty_when_no_live_channels() -> None:
    assert symbols_from_channels(["screener:*", "alerts"]) == []


def test_handle_subscribe_updates_registry_and_publishes_view() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(session, {"type": "subscribe", "channels": ["live:INFY"]})

        assert session.channels == {"live:INFY"}
        publisher.publish_view.assert_awaited_once_with("s1", ["INFY"])

    asyncio.run(run())


def test_subscribe_with_last_seq_sends_resync_required() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(
            session, {"type": "subscribe", "channels": ["live:INFY"], "last_seq": 42}
        )

        session.sender.send_json.assert_awaited_once()
        (sent,) = session.sender.send_json.await_args.args
        assert sent["type"] == "resync_required"

    asyncio.run(run())


def test_subscribe_without_last_seq_does_not_send_resync_required() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        session.sender = AsyncMock()
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(session, {"type": "subscribe", "channels": ["live:INFY"]})

        session.sender.send_json.assert_not_called()

    asyncio.run(run())


def test_handle_unsubscribe_updates_registry_and_publishes_view() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        registry.subscribe("s1", ["live:INFY", "live:TCS"])
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(session, {"type": "unsubscribe", "channels": ["live:INFY"]})

        assert session.channels == {"live:TCS"}
        publisher.publish_view.assert_awaited_once_with("s1", ["TCS"])

    asyncio.run(run())


def test_handle_ping_does_nothing() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(session, {"type": "ping"})

        publisher.publish_view.assert_not_called()

    asyncio.run(run())


def test_unknown_message_type_is_ignored() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher, _clock())

        await handler.handle_message(session, {"type": "future_feature"})

        publisher.publish_view.assert_not_called()

    asyncio.run(run())
