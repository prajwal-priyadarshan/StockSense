"""Applying Skeptic challenges to the belief inputs (TRD §10 step 4).

Downweight multiplies a targeted key's reliability by a factor in (0, 1], so it can only remove
influence. Widen scales the quantile spread by a factor of at least 1, so it can only add
dispersion. Block marks the belief as not actionable. Nothing here can raise a scenario's
probability, which is the rule the Skeptic is built around.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from typing import Protocol

from stocksense_belief.engine import WeightedEvidence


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
        replace(item, reliability=item.reliability * factors.get(item.key, 1.0)) for item in items
    ]


def widen_factor(challenges: Iterable[ChallengeLike]) -> float:
    factor = 1.0
    for challenge in challenges:
        if challenge.action == "widen":
            factor *= challenge.factor
    return factor


def is_blocked(challenges: Iterable[ChallengeLike]) -> bool:
    return any(challenge.action == "block" for challenge in challenges)
