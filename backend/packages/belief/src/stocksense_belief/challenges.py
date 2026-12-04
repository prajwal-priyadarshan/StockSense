"""Applying Skeptic challenges to the belief inputs (TRD §10 step 4).

Downweight multiplies a targeted key's reliability by a factor in (0, 1], so it can only remove
influence. Widen scales the quantile spread by a factor of at least 1, so it can only add
dispersion. Block marks the belief as not actionable. Nothing here can raise a scenario's
probability, which is the rule the Skeptic is built around.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from typing import Final, Protocol

from stocksense_belief.engine import WeightedEvidence, compute_belief
from stocksense_belief.lr import LRTable


class ChallengeLike(Protocol):
    @property
    def action(self) -> str: ...

    @property
    def target_keys(self) -> tuple[str, ...]: ...

    @property
    def factor(self) -> float: ...


def apply_downweights(
    items: Sequence[WeightedEvidence], challenges: Iterable[ChallengeLike]
) -> list[WeightedEvidence]:
    factors: dict[str, float] = {}
    for challenge in challenges:
        if challenge.action != "downweight":
            continue
        for key in challenge.target_keys:
            factors[key] = min(factors.get(key, 1.0), challenge.factor)
    return [
        replace(
            item,
            reliability=item.reliability * factors.get(item.key, 1.0),
            skeptic_factor=item.skeptic_factor * factors.get(item.key, 1.0),
        )
        for item in items
    ]


def widen_factor(challenges: Iterable[ChallengeLike]) -> float:
    factor = 1.0
    for challenge in challenges:
        if challenge.action == "widen":
            factor *= challenge.factor
    return factor


def is_blocked(challenges: Iterable[ChallengeLike]) -> bool:
    return any(challenge.action == "block" for challenge in challenges)


# The sensitivity check (F-25) applies to beliefs dated on or after this day, in the live engine and
# in the end-of-day job alike. Earlier beliefs were issued without it and must reproduce exactly.
SENSITIVITY_FROM: Final = date(2026, 11, 17)
SENSITIVITY_WIDEN: Final = 1.25  # how much a fragile belief widens its range
MAX_SENSITIVITY_ITEMS: Final = 40
# The regime-mismatch check applies from this day, for the same reason.
REGIME_CHECK_FROM: Final = date(2026, 12, 5)


def sensitivity_keys(
    items: Sequence[WeightedEvidence], lr: LRTable, horizon: int, tau: float
) -> tuple[str, ...]:
    """The evidence keys whose single removal changes which scenario leads, or () when the belief
    is not fragile. One item cannot decide a belief that rests on dozens, so beyond
    MAX_SENSITIVITY_ITEMS the check is skipped; it costs one recomputation per distinct item."""
    if not 2 <= len(items) <= MAX_SENSITIVITY_ITEMS:
        return ()

    def leader(group: Sequence[WeightedEvidence]) -> str:
        probs = compute_belief(group, lr, horizon, tau=tau).probabilities
        return max(sorted(probs, key=lambda s: s.value), key=lambda s: probs[s]).value

    base = leader(items)
    flips: set[str] = set()
    tried: set[WeightedEvidence] = set()
    for i, item in enumerate(items):
        if item in tried:
            continue  # an identical item has an identical effect
        tried.add(item)
        if leader([it for j, it in enumerate(items) if j != i]) != base:
            flips.add(item.key)
    return tuple(sorted(flips))
