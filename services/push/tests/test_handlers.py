import asyncio
from unittest.mock import AsyncMock

from stocksense_push.handlers import PushConnectionHandler, symbols_from_channels
from stocksense_push.sessions import SessionRegistry


def test_symbols_from_channels_extracts_live_symbols() -> None:
    assert symbols_from_channels(["live:INFY", "screener:*", "live:TCS"]) == ["INFY", "TCS"]


def test_symbols_from_channels_empty_when_no_live_channels() -> None:
    assert symbols_from_channels(["screener:*", "alerts"]) == []


def test_handle_subscribe_updates_registry_and_publishes_view() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher)

        await handler.handle_message(session, {"type": "subscribe", "channels": ["live:INFY"]})

        assert session.channels == {"live:INFY"}
        publisher.publish_view.assert_awaited_once_with("s1", ["INFY"])

    asyncio.run(run())


def test_handle_unsubscribe_updates_registry_and_publishes_view() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        registry.subscribe("s1", ["live:INFY", "live:TCS"])
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher)

        await handler.handle_message(session, {"type": "unsubscribe", "channels": ["live:INFY"]})

        assert session.channels == {"live:TCS"}
        publisher.publish_view.assert_awaited_once_with("s1", ["TCS"])

    asyncio.run(run())


def test_handle_ping_does_nothing() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher)

        await handler.handle_message(session, {"type": "ping"})

        publisher.publish_view.assert_not_called()

    asyncio.run(run())


def test_unknown_message_type_is_ignored() -> None:
    async def run() -> None:
        registry = SessionRegistry()
        session = registry.create("s1")
        publisher = AsyncMock()
        handler = PushConnectionHandler(registry, publisher)

        await handler.handle_message(session, {"type": "future_feature"})

        publisher.publish_view.assert_not_called()

    asyncio.run(run())
