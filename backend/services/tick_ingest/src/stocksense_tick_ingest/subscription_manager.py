"""Subscription diffing: desired = universe ∪ watchlist ∪ currently-viewed symbols
(PHASE-02 §6.4.2).
"""

from __future__ import annotations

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
        self._watchlist: frozenset[str] = frozenset()
        self._viewed_by_session: dict[str, frozenset[str]] = {}
        self._subscribed: frozenset[str] = frozenset()

    def set_universe(self, symbols: frozenset[str]) -> None:
        self._universe = symbols

    def set_watchlist(self, symbols: frozenset[str]) -> None:
        self._watchlist = symbols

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
        return self._universe | self._watchlist | frozenset(viewed)

    def diff(self) -> SubscriptionDiff:
        desired = self.desired
        return SubscriptionDiff(
            to_add=frozenset(desired - self._subscribed),
            to_remove=frozenset(self._subscribed - desired),
        )

    def apply(self, diff: SubscriptionDiff) -> None:
        """Record that `diff` was actually applied to the broker connection."""
        self._subscribed = (self._subscribed | diff.to_add) - diff.to_remove
