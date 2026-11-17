"""Keeps the five lists current (E-44).

`belief.updated` events update the state and mark it dirty; a short timer recomputes the lists when
dirty, and a slower timer recomputes regardless (the periodic full recompute), so a missed event
can never leave a list wrong for long. A list is written to Redis (a sorted set plus a hash of
reasons, replaced in one transaction) every time it is recomputed, and `screener.updated` is
published only when the order of a list actually changed.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from stocksense_clock import Clock
from stocksense_observability import get_logger
from stocksense_observability.metrics import counter

from stocksense_ranking.lists import (
    LIST_NAMES,
    BeliefView,
    History,
    RankedItem,
    rank_all,
)

logger = get_logger(__name__)
lists_published_total = counter("screener_lists_published", "Ranked lists announced", ["list"])


def list_key(name: str, horizon: int) -> str:
    return f"screener:{name}:{horizon}"


def reasons_key(name: str, horizon: int) -> str:
    return f"screener:{name}:{horizon}:reasons"


class ListStore(Protocol):
    async def replace_ranked(
        self, list_key: str, scores: dict[str, float], reasons_key: str, reasons: dict[str, str]
    ) -> None: ...


class Announcer(Protocol):
    async def announce(
        self, name: str, horizon: int, symbols: list[str], computed_at: datetime
    ) -> None: ...


class RankingService:
    def __init__(
        self,
        store: ListStore,
        announcer: Announcer,
        clock: Clock,
        horizons: Iterable[int] = (1, 5, 20),
    ) -> None:
        self._store = store
        self._announcer = announcer
        self._clock = clock
        self._horizons = tuple(horizons)
        self._views: dict[tuple[str, int], BeliefView] = {}
        self._history = History()
        self._dirty = False
        self._last: dict[tuple[str, int], list[str]] = {}

    @property
    def universe_size(self) -> int:
        return len({symbol for symbol, _ in self._views})

    def on_belief(self, view: BeliefView) -> None:
        current = self._views.get((view.symbol, view.horizon))
        if current is not None and current.computed_at > view.computed_at:
            return  # a late, older delivery never overwrites newer state
        self._views[(view.symbol, view.horizon)] = view
        self._history.add(view)
        self._dirty = True

    async def recompute_if_dirty(self) -> int:
        if not self._dirty:
            return 0
        return await self.recompute()

    async def recompute(self) -> int:
        """Rank every list at every horizon and write them. Returns how many changed order."""
        self._dirty = False
        now = self._clock.now()
        ranked = rank_all(
            sorted(self._views.values(), key=lambda v: (v.symbol, v.horizon)),
            self._horizons,
            history=self._history,
        )
        changed = 0
        for (name, horizon), items in ranked.items():
            await self._write(name, horizon, items)
            symbols = [i.symbol for i in items]
            if self._last.get((name, horizon)) != symbols:
                self._last[(name, horizon)] = symbols
                await self._announcer.announce(name, horizon, symbols, now)
                lists_published_total.labels(list=name).inc()
                changed += 1
        return changed

    async def _write(self, name: str, horizon: int, items: list[RankedItem]) -> None:
        await self._store.replace_ranked(
            list_key(name, horizon),
            {i.symbol: i.score for i in items},
            reasons_key(name, horizon),
            {i.symbol: json.dumps({"score": i.score, "reasons": list(i.reasons)}) for i in items},
        )


__all__ = ["LIST_NAMES", "RankingService", "list_key", "reasons_key"]
