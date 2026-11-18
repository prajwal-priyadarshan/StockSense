"""Applies the desired subscription set to the live feed (PHASE-02 §6.4.2).

Loads universe ∪ watchlist from Postgres, resolves symbols to broker instrument tokens via the
instrument master, diffs against what is subscribed and issues incremental subscribe/unsubscribe
calls. It also keeps the token -> symbol map the tick handler uses to key `market.ticks`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Protocol

from stocksense_clock import Clock
from stocksense_domain import Instrument, Symbol
from stocksense_market_data import TickFeed
from stocksense_observability import get_logger
from stocksense_schemas import ViewSubscriptionsPayload
from stocksense_schemas.envelope import EventEnvelope
from stocksense_tenancy import TenantContext

from stocksense_tick_ingest.subscription_manager import SubscriptionDiff, SubscriptionManager

logger = get_logger(__name__)


async def handle_view_subscriptions(
    envelope: EventEnvelope[ViewSubscriptionsPayload], manager: SubscriptionManager
) -> None:
    """Folds a push-gateway session's currently-viewed symbols into the desired subscription set
    (PHASE-02 §6.4.2/§6.7.4) — an empty `symbols` list clears that session's contribution (it
    navigated away or disconnected). Doesn't itself call `apply()`: the next periodic refresh
    picks up the change, same as universe/watchlist updates."""
    payload = envelope.payload
    manager.set_viewed(payload.session_id, frozenset(payload.symbols))


class AllWatchlistsSource(Protocol):
    async def active_symbols_by_tenant(self, as_of: datetime) -> dict[uuid.UUID, set[str]]: ...


class UniverseSource(Protocol):
    async def current(self, name: str, as_of: datetime) -> list[str]: ...


class WatchlistSource(Protocol):
    async def current(
        self, ctx: TenantContext, user_id: uuid.UUID, as_of: datetime
    ) -> list[str]: ...


class InstrumentSource(Protocol):
    async def find_by_symbol(self, symbol: Symbol, as_of: datetime) -> Instrument | None: ...


class SubscriptionSync:
    def __init__(
        self,
        clock: Clock,
        manager: SubscriptionManager,
        feed: TickFeed,
        universes: UniverseSource,
        watchlists: WatchlistSource,
        instruments: InstrumentSource,
        instrument_to_symbol: dict[int, str],
        *,
        universe_name: str,
        user_id: uuid.UUID,
        ctx: TenantContext,
        all_watchlists: AllWatchlistsSource | None = None,
    ) -> None:
        self._clock = clock
        self._manager = manager
        self._feed = feed
        self._universes = universes
        self._watchlists = watchlists
        self._instruments = instruments
        self._instrument_to_symbol = instrument_to_symbol
        self._universe_name = universe_name
        self._user_id = user_id
        self._ctx = ctx  # the single-user fallback when no all-workspaces source is given
        self._all_watchlists = all_watchlists
        self._token_by_symbol: dict[str, int] = {}

    async def refresh(self) -> None:
        now = self._clock.now()
        universe = await self._universes.current(self._universe_name, now)
        self._manager.set_universe(frozenset(universe))
        if self._all_watchlists is not None:
            # Every active workspace's symbols; one that has gone (suspended, deleted) drops out.
            by_tenant = await self._all_watchlists.active_symbols_by_tenant(now)
            self._manager.set_all_watchlists({t: frozenset(s) for t, s in by_tenant.items()})
        else:
            watchlist = await self._watchlists.current(self._ctx, self._user_id, now)
            self._manager.set_watchlist(frozenset(watchlist))
        await self.apply()

    async def apply(self) -> None:
        """Diff desired vs subscribed and push the change to the feed. Symbols missing from the
        instrument master are logged and left out of the applied set, so they are retried on the
        next refresh (e.g. after the daily instrument sync)."""
        diff = self._manager.diff()
        if diff.is_empty:
            return

        now = self._clock.now()
        add_tokens: list[int] = []
        resolved_add: set[str] = set()
        for symbol in sorted(diff.to_add):
            instrument = await self._instruments.find_by_symbol(Symbol.parse(symbol), now)
            if instrument is None:
                logger.warning("subscription_symbol_unresolved", extra={"symbol": symbol})
                continue
            token = instrument.instrument_token
            self._token_by_symbol[symbol] = token
            self._instrument_to_symbol[token] = symbol
            add_tokens.append(token)
            resolved_add.add(symbol)

        remove_tokens = [
            self._token_by_symbol.pop(s)
            for s in sorted(diff.to_remove)
            if s in self._token_by_symbol
        ]
        for token in remove_tokens:
            self._instrument_to_symbol.pop(token, None)

        if add_tokens:
            self._feed.subscribe(add_tokens)
        if remove_tokens:
            self._feed.unsubscribe(remove_tokens)

        self._manager.apply(SubscriptionDiff(frozenset(resolved_add), diff.to_remove))
        logger.info(
            "subscriptions_applied",
            extra={"added": len(add_tokens), "removed": len(remove_tokens)},
        )
