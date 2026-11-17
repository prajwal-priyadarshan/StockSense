"""The five ranked lists and how each one scores (PHASE-04 §6.7, E-43, E-45).

Every list is computed over the whole universe and carries, per item, the reason it ranks there.
Class S: nothing here knows about a tenant; the gateway narrows a list to a tenant's watchlist.

Scores (higher ranks first):

* strongest_calibrated_setups: beliefs with an edge, by abs(P(rerate) - P(derate)).
* belief_shift_15m: beliefs that moved over the last 15 minutes, by the largest move of any
  scenario, in probability.
* regime_unusual_activity: beliefs driven by a volatility regime or a volume spike, by the summed
  weight of those drivers.
* evidence_trend_conflict: beliefs fed by both bullish and bearish evidence, or flagged by the
  Skeptic, by the smaller of the bullish and bearish weights.
* no_edge_universe: beliefs that trip a no-edge condition, by reason count, then least evidence.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from stocksense_agents.skeptic import BEARISH_KEYS, BULLISH_KEYS

STRONGEST: Final = "strongest_calibrated_setups"
SHIFT: Final = "belief_shift_15m"
REGIME: Final = "regime_unusual_activity"
CONFLICT: Final = "evidence_trend_conflict"
NO_EDGE: Final = "no_edge_universe"
LIST_NAMES: Final[tuple[str, ...]] = (STRONGEST, SHIFT, REGIME, CONFLICT, NO_EDGE)

SHIFT_WINDOW: Final = timedelta(minutes=15)
MIN_SHIFT: Final = 0.01  # a move under one probability point is noise, not a shift
DEFAULT_LIMIT: Final = 20


@dataclass(frozen=True)
class BeliefView:
    symbol: str
    horizon: int
    probabilities: Mapping[str, float]  # rerate / range / derate
    no_edge: bool
    no_edge_reasons: tuple[str, ...]
    top_keys: tuple[tuple[str, float], ...]
    challenge_checks: tuple[str, ...]
    total_weight: float
    computed_at: datetime


@dataclass(frozen=True)
class RankedItem:
    symbol: str
    horizon: int
    score: float
    reasons: tuple[str, ...]


class History:
    """Recent probabilities per (symbol, horizon), for the 15-minute shift list."""

    def __init__(self, window: timedelta = SHIFT_WINDOW) -> None:
        self._window = window
        self._samples: dict[tuple[str, int], deque[tuple[datetime, Mapping[str, float]]]] = {}

    def add(self, view: BeliefView) -> None:
        samples = self._samples.setdefault((view.symbol, view.horizon), deque())
        if samples and samples[-1][0] >= view.computed_at:
            return  # out-of-order or repeated delivery: keep the newer
        samples.append((view.computed_at, dict(view.probabilities)))
        horizon_start = view.computed_at - self._window
        while len(samples) > 1 and samples[1][0] <= horizon_start:
            samples.popleft()  # keep one sample at or before the window start as the baseline

    def shift(self, view: BeliefView) -> tuple[float, str] | None:
        samples = self._samples.get((view.symbol, view.horizon))
        if not samples or len(samples) < 2:
            return None
        start_time, start = samples[0]
        best = max(sorted(view.probabilities), key=lambda k: abs(view.probabilities[k] - start[k]))
        move = view.probabilities[best] - start[best]
        minutes = (view.computed_at - start_time).total_seconds() / 60
        return abs(move), f"{best} moved {move:+.3f} in {minutes:.0f} min"


def _side(probs: Mapping[str, float]) -> float:
    return probs["rerate"] - probs["derate"]


def _drivers(view: BeliefView) -> list[str]:
    return [f"driven by {key} (weight {weight:.2f})" for key, weight in view.top_keys]


def _is_bullish(key: str) -> bool:
    return any(key.endswith(k) or k in key for k in BULLISH_KEYS)


def _is_bearish(key: str) -> bool:
    return any(key.endswith(k) or k in key for k in BEARISH_KEYS)


def rank(
    name: str,
    views: Iterable[BeliefView],
    horizon: int,
    *,
    history: History | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[RankedItem]:
    """The ranked items of one list at one horizon. Ties break on symbol, so a list is stable."""
    items: list[RankedItem] = []
    for view in sorted(views, key=lambda v: v.symbol):
        if view.horizon != horizon:
            continue
        item = _score(name, view, history)
        if item is not None:
            items.append(item)
    items.sort(key=lambda i: (-i.score, i.symbol))
    return items[:limit]


def _score(name: str, view: BeliefView, history: History | None) -> RankedItem | None:
    probs = view.probabilities
    if name == STRONGEST:
        if view.no_edge:
            return None
        lean = _side(probs)
        side = "re-rating" if lean > 0 else "de-rating"
        reasons = (f"{side} lead of {abs(lean):.2f}", *_drivers(view))
        return RankedItem(view.symbol, view.horizon, abs(lean), reasons)

    if name == SHIFT:
        moved = history.shift(view) if history is not None else None
        if moved is None or moved[0] < MIN_SHIFT:
            return None
        return RankedItem(view.symbol, view.horizon, moved[0], (moved[1], *_drivers(view)))

    if name == REGIME:
        drivers = [(k, w) for k, w in view.top_keys if "vol_regime" in k or "volume_spike" in k]
        if not drivers:
            return None
        reasons = tuple(f"{k} is active (weight {w:.2f})" for k, w in drivers)
        return RankedItem(view.symbol, view.horizon, sum(w for _, w in drivers), reasons)

    if name == CONFLICT:
        bull = sum(w for k, w in view.top_keys if _is_bullish(k))
        bear = sum(w for k, w in view.top_keys if _is_bearish(k))
        flagged = "conflict" in view.challenge_checks
        if not flagged and not (bull > 0 and bear > 0):
            return None
        reasons = (
            f"bullish weight {bull:.2f} against bearish weight {bear:.2f}",
            *(["the Skeptic flagged a conflict"] if flagged else []),
        )
        return RankedItem(view.symbol, view.horizon, max(min(bull, bear), 1e-9), reasons)

    if name == NO_EDGE:
        if not view.no_edge:
            return None
        # More reasons rank first; among equals, the least evidence first.
        score = len(view.no_edge_reasons) + 1.0 / (1.0 + view.total_weight)
        return RankedItem(view.symbol, view.horizon, score, view.no_edge_reasons)

    raise ValueError(f"unknown list {name!r}")


def rank_all(
    views: Sequence[BeliefView],
    horizons: Iterable[int],
    *,
    history: History | None = None,
    limit: int = DEFAULT_LIMIT,
) -> dict[tuple[str, int], list[RankedItem]]:
    return {
        (name, h): rank(name, views, h, history=history, limit=limit)
        for name in LIST_NAMES
        for h in sorted(horizons)
    }
