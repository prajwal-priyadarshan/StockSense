"""Evidence that has not worked in the current market regime (MULTI-AGENT-PLATFORM-PLAN phase 5).

A key's lean is the log of how much more often a rise than a fall followed it, against that
period's own base rates. A key that leans one way over all history and not that way on sessions
of today's regime has not earned the same weight today."""

from __future__ import annotations

import math
from typing import Final

from stocksense_domain import Scenario

from stocksense_belief.lr import LRTable

MIN_REGIME_OBS: Final = 100  # fewer cases in the regime than this prove nothing either way
MIN_LEAN: Final = 0.05  # a key with less overall lean than this has nothing to lose


def _lean(table: LRTable, key: str, horizon: int) -> float:
    ratios = table.likelihood_ratios(key, horizon)
    return math.log(ratios[Scenario.RERATE] / ratios[Scenario.DERATE])


def regime_mismatches(overall: LRTable, in_regime: LRTable, horizon: int) -> tuple[str, ...]:
    keys = sorted(key for key, h in overall.lr if h == horizon)
    return tuple(
        key
        for key in keys
        if in_regime.observations(key, horizon) >= MIN_REGIME_OBS
        and abs(_lean(overall, key, horizon)) >= MIN_LEAN
        and _lean(overall, key, horizon) * _lean(in_regime, key, horizon) <= 0
    )
