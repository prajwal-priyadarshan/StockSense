"""The Skeptic's code checks (TRD §11, PHASE-05 §6.8). Each check looks at a belief and may raise
a challenge. A challenge can lower a source's weight, widen the range, or block the belief. None
of them can raise confidence, and the belief engine enforces that (see `stocksense_belief`).

These are the deterministic checks. The LLM-based Skeptic review, which reads the narrative
against its evidence, is not built yet because no model is configured in this environment.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from stocksense_observability.metrics import counter

challenges_total = counter("challenges", "Skeptic challenges raised, by check", ["check"])

Action = Literal["downweight", "widen", "block"]

STALE_CALENDAR_DAYS = 4
CONCENTRATION_LIMIT = (
    0.6  # one cluster carrying more than this share of weight looks like one story
)
CONFLICT_MIN_WEIGHT = 0.25  # bullish and bearish keys both this heavy means real disagreement
SINGLE_SOURCE_FACTOR = 0.7  # weight kept by an event claim only one outlet reported
REGIME_FACTOR = 0.5  # weight kept by a key that has not worked in today's market regime
THIN_SAMPLE_OBS = 100  # a key fitted on fewer observations than this is not trusted


@dataclass(frozen=True)
class Challenge:
    check: str
    action: Action
    target_keys: tuple[str, ...]
    factor: float  # downweight: multiplier in (0, 1]; widen: multiplier >= 1; block: unused

    def __post_init__(self) -> None:
        if self.action == "downweight" and not 0.0 < self.factor <= 1.0:
            raise ValueError("a downweight factor must be in (0, 1]")
        if self.action == "widen" and self.factor < 1.0:
            raise ValueError("a widen factor must be at least 1")


BULLISH_KEYS = ("breakout_20d:strong", "cross_up:strong", "gap_up:strong", "vol_regime_low")
BEARISH_KEYS = ("breakdown_20d:strong", "cross_down:strong", "gap_down:strong", "vol_regime_high")


def run_skeptic(
    *,
    as_of: date,
    last_bar: date,
    evidence_dates: Mapping[str, date],
    key_weights: Mapping[str, float],
    cluster_weights: Mapping[str, float],
    cluster_keys: Mapping[str, Sequence[str]],
    observations: Mapping[str, int],
    total_weight: float,
    cluster_sources: Mapping[str, int] | None = None,
    regime_mismatched: Collection[str] = (),
) -> list[Challenge]:
    challenges: list[Challenge] = []

    if (as_of - last_bar).days > STALE_CALENDAR_DAYS:
        challenges.append(Challenge("staleness", "block", (), 1.0))

    future = sorted(k for k, d in evidence_dates.items() if d > as_of)
    if future:
        # Evidence dated after the belief is a look-ahead bug. The engine must never produce it,
        # so the belief is blocked rather than trusted.
        challenges.append(Challenge("look_ahead", "block", tuple(future), 1.0))

    if total_weight > 0:
        for cluster, weight in sorted(cluster_weights.items()):
            share = weight / total_weight
            if share > CONCENTRATION_LIMIT:
                keys = tuple(sorted(cluster_keys.get(cluster, ())))
                if keys:
                    challenges.append(Challenge("concentration", "downweight", keys, 0.7))

    thin = tuple(
        sorted(
            k
            for k, weight in key_weights.items()
            if weight > 0 and observations.get(k, 0) < THIN_SAMPLE_OBS
        )
    )
    if thin:
        challenges.append(Challenge("thin_sample", "downweight", thin, 0.5))

    mismatched = tuple(sorted(k for k in regime_mismatched if key_weights.get(k, 0.0) > 0))
    if mismatched:
        challenges.append(Challenge("regime_mismatch", "downweight", mismatched, REGIME_FACTOR))

    if cluster_sources:
        # F-24: an event claim reported by one outlet only is weaker than one that several
        # independent outlets agree on. Only event evidence has sources to count.
        single = sorted(
            {
                k
                for cluster, keys in cluster_keys.items()
                if cluster_sources.get(cluster) == 1
                for k in keys
                if k.startswith("event.") and key_weights.get(k, 0.0) > 0
            }
        )
        if single:
            challenges.append(
                Challenge("single_source", "downweight", tuple(single), SINGLE_SOURCE_FACTOR)
            )

    bull = sum(w for k, w in key_weights.items() if k in BULLISH_KEYS)
    bear = sum(w for k, w in key_weights.items() if k in BEARISH_KEYS)
    if bull >= CONFLICT_MIN_WEIGHT and bear >= CONFLICT_MIN_WEIGHT:
        challenges.append(
            Challenge("conflict", "widen", tuple(sorted(BULLISH_KEYS + BEARISH_KEYS)), 1.3)
        )
    for challenge in challenges:
        challenges_total.labels(challenge.check).inc()
    return challenges
