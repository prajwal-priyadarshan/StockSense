import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from stocksense_clock import ReplayClock
from stocksense_domain import Instrument, Symbol
from stocksense_tenancy import TenantContext
from stocksense_tick_ingest.subscription_manager import SubscriptionManager
from stocksense_tick_ingest.subscription_sync import SubscriptionSync

NOW = datetime(2026, 9, 24, 4, 0, tzinfo=UTC)


class FakeFeed:
    def __init__(self) -> None:
        self.subscribed: list[list[int]] = []
        self.unsubscribed: list[list[int]] = []

    def subscribe(self, tokens: list[int]) -> None:
        self.subscribed.append(tokens)

    def unsubscribe(self, tokens: list[int]) -> None:
        self.unsubscribed.append(tokens)


class FakeSymbols:
    """Stands in for both the universes and watchlists repositories."""

    def __init__(self, symbols: list[str]) -> None:
        self.symbols = symbols

    async def current(self, *args: Any) -> list[str]:  # noqa: ANN401
        """(universe_name, as_of) for universes; (ctx, user_id, as_of) for watchlists."""
        return self.symbols


class FakeInstruments:
    def __init__(self, tokens: dict[str, int]) -> None:
        self.tokens = tokens

    async def find_by_symbol(self, symbol: Symbol, as_of: datetime) -> Instrument | None:
        token = self.tokens.get(symbol.value)
        if token is None:
            return None
        return Instrument(
            instrument_token=token,
            trading_symbol=symbol,
            exchange="NSE",
            segment="NSE",
            lot_size=1,
            tick_size=0.05,
        )


def _make(
    universe: list[str], watchlist: list[str], tokens: dict[str, int]
) -> tuple[SubscriptionSync, FakeFeed, FakeSymbols, FakeInstruments, dict[int, str]]:
    feed = FakeFeed()
    universes = FakeSymbols(universe)
    instruments = FakeInstruments(tokens)
    mapping: dict[int, str] = {}
    sync = SubscriptionSync(
        ReplayClock(NOW, holidays=frozenset()),
        SubscriptionManager(),
        feed,  # type: ignore[arg-type]
        universes,
        FakeSymbols(watchlist),
        instruments,
        mapping,
        universe_name="nifty50",
        user_id=uuid.uuid4(),
        ctx=TenantContext.for_system(uuid.uuid4()),
    )
    return sync, feed, universes, instruments, mapping


def test_subscribes_union_of_universe_and_watchlist() -> None:
    sync, feed, _, _, mapping = _make(
        ["INFY", "TCS"], ["TCS", "SBIN"], {"INFY": 1, "TCS": 2, "SBIN": 3}
    )
    asyncio.run(sync.refresh())
    assert len(feed.subscribed) == 1
    assert sorted(feed.subscribed[0]) == [1, 2, 3]
    assert mapping == {1: "INFY", 2: "TCS", 3: "SBIN"}


def test_second_refresh_is_incremental() -> None:
    sync, feed, universes, _, mapping = _make(["INFY"], [], {"INFY": 1, "TCS": 2})
    asyncio.run(sync.refresh())
    universes.symbols = ["TCS"]
    asyncio.run(sync.refresh())
    assert feed.subscribed == [[1], [2]]
    assert feed.unsubscribed == [[1]]
    assert mapping == {2: "TCS"}


def test_unresolved_symbol_is_skipped_then_retried() -> None:
    sync, feed, _, instruments, mapping = _make(["INFY", "NEWCO"], [], {"INFY": 1})
    asyncio.run(sync.refresh())
    assert feed.subscribed == [[1]]
    assert mapping == {1: "INFY"}

    instruments.tokens["NEWCO"] = 9
    asyncio.run(sync.refresh())
    assert feed.subscribed == [[1], [9]]


def test_no_change_makes_no_feed_calls() -> None:
    sync, feed, _, _, _ = _make(["INFY"], [], {"INFY": 1})
    asyncio.run(sync.refresh())
    asyncio.run(sync.refresh())
    assert feed.subscribed == [[1]]
    assert feed.unsubscribed == []
