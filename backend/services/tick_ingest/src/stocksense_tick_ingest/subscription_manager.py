"""Subscription diffing: desired = universe ∪ every active workspace's watchlist ∪ currently-viewed
symbols (PHASE-02 §6.4.2, REMAINING-WORK C-12 to C-15).

The broker is subscribed to each distinct symbol once, however many workspaces want it: a symbol's
reference count is the number of workspaces wanting it (plus the universe floor), it is subscribed
when that goes 0 to 1 and unsubscribed at 1 to 0, and the universe is a floor that stays subscribed
with no workspace online. `reference_counts` is rebuilt from the sources on every call, so a replay
or a restart cannot double count.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class SubscriptionDiff:
    to_add: frozenset[str]
    to_remove: frozenset[str]

    @property
    def is_empty(self) -> bool:
        return not self.to_add and not self.to_remove


class SubscriptionManager:
    """Tracks the desired subscription set from three independent sources and diffs it against
    what's currently subscribed, so the connection manager only issues incremental
    subscribe/unsubscribe calls.
    """

    def __init__(self) -> None:
        self._universe: frozenset[str] = frozenset()
        self._watchlists: dict[uuid.UUID, frozenset[str]] = {}
        self._viewed_by_session: dict[str, frozenset[str]] = {}
        self._subscribed: frozenset[str] = frozenset()

    def set_universe(self, symbols: frozenset[str]) -> None:
        self._universe = symbols

    _SINGLE = uuid.UUID(int=0)  # the one workspace of a single-user deployment

    def set_watchlist(self, symbols: frozenset[str], tenant: uuid.UUID | None = None) -> None:
        """One workspace's watched symbols (replacing its previous set)."""
        key = tenant if tenant is not None else self._SINGLE
        if symbols:
            self._watchlists[key] = symbols
        else:
            self._watchlists.pop(key, None)

    def set_all_watchlists(self, by_tenant: dict[uuid.UUID, frozenset[str]]) -> None:
        """Replace every workspace's watchlist at once (a refresh from the database). A workspace
        that is missing from `by_tenant` (suspended, deleted, broker disconnected) stops
        contributing, so its symbols drop out when nobody else wants them (C-18)."""
        self._watchlists = {t: s for t, s in by_tenant.items() if s}

    def forget_tenant(self, tenant: uuid.UUID) -> None:
        self._watchlists.pop(tenant, None)

    def reference_counts(self) -> Counter[str]:
        """How many workspaces want each symbol. The universe is a floor, not a workspace, so it is
        reported separately by `universe_floor`."""
        counts: Counter[str] = Counter()
        for symbols in self._watchlists.values():
            counts.update(symbols)
        return counts

    @property
    def universe_floor(self) -> frozenset[str]:
        return self._universe

    def set_viewed(self, session_id: str, symbols: frozenset[str]) -> None:
        """Symbols `session_id` is currently viewing, from `view.subscriptions` (empty clears
        that session's contribution — e.g. it navigated away or disconnected)."""
        if symbols:
            self._viewed_by_session[session_id] = symbols
        else:
            self._viewed_by_session.pop(session_id, None)

    @property
    def desired(self) -> frozenset[str]:
        viewed: set[str] = set()
        for symbols in self._viewed_by_session.values():
            viewed |= symbols
        wanted: set[str] = set(self._universe) | viewed
        for symbols in self._watchlists.values():
            wanted |= symbols
        return frozenset(wanted)

    def diff(self) -> SubscriptionDiff:
        desired = self.desired
        return SubscriptionDiff(
            to_add=frozenset(desired - self._subscribed),
            to_remove=frozenset(self._subscribed - desired),
        )

    def apply(self, diff: SubscriptionDiff) -> None:
        """Record that `diff` was actually applied to the broker connection."""
        self._subscribed = (self._subscribed | diff.to_add) - diff.to_remove
