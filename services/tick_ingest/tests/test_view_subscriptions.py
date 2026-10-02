import asyncio
from datetime import UTC, datetime

from stocksense_schemas import ViewSubscriptionsPayload, build_envelope
from stocksense_tick_ingest.subscription_manager import SubscriptionManager
from stocksense_tick_ingest.subscription_sync import handle_view_subscriptions

NOW = datetime(2026, 9, 24, 4, 0, tzinfo=UTC)


def _envelope(session_id: str, symbols: list[str]):
    payload = ViewSubscriptionsPayload(session_id=session_id, symbols=symbols)
    return build_envelope(payload, producer="push-gateway@0.1.0", known_time=NOW)


def test_handle_view_subscriptions_adds_session_to_desired_set() -> None:
    async def run() -> None:
        manager = SubscriptionManager()
        await handle_view_subscriptions(_envelope("s1", ["WIPRO"]), manager)
        assert manager.desired == frozenset({"WIPRO"})

    asyncio.run(run())


def test_handle_view_subscriptions_with_empty_symbols_clears_session() -> None:
    async def run() -> None:
        manager = SubscriptionManager()
        await handle_view_subscriptions(_envelope("s1", ["WIPRO"]), manager)
        await handle_view_subscriptions(_envelope("s1", []), manager)
        assert manager.desired == frozenset()

    asyncio.run(run())


def test_handle_view_subscriptions_tracks_multiple_sessions_independently() -> None:
    async def run() -> None:
        manager = SubscriptionManager()
        await handle_view_subscriptions(_envelope("s1", ["INFY"]), manager)
        await handle_view_subscriptions(_envelope("s2", ["TCS"]), manager)
        assert manager.desired == frozenset({"INFY", "TCS"})

    asyncio.run(run())
