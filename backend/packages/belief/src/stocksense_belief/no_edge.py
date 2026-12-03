"""No-edge conditions (ARCHITECTURE §6.5). A belief that trips any of these is shown as "no
edge" with its reasons, so the product says so instead of presenting a weak call as a view."""

from __future__ import annotations

from collections.abc import Mapping

from stocksense_domain import Scenario

from stocksense_belief.track import ShiftTrack, track_reasons

MAX_PROBABILITY_FLOOR = 0.45  # no scenario above this means no clear view
WIDTH80_LIMIT = {1: 0.06, 5: 0.12, 20: 0.25}  # log-return width of the 80% interval, by horizon
MIN_TOTAL_WEIGHT = 0.5  # effective evidence weight below this is too little to act on


def no_edge_reasons(
    probabilities: Mapping[Scenario, float],
    *,
    horizon: int,
    width80: float,
    total_weight: float,
    calibration_failing: bool,
    data_stale: bool,
    evidence_ignored: bool = False,
    prior: Mapping[Scenario, float] | None = None,
    track: ShiftTrack | None = None,
) -> list[str]:
    """`evidence_ignored` is true when the horizon's fitted tempering tau is zero: the fit found no
    out-of-sample value in the evidence, so every symbol's belief is the same base rate.

    With `prior` and `track` (beliefs from `track.EDGE_RULE_FROM` on), a belief is an edge only when
    it moved away from the base rate by an amount that has beaten the base rate before. Without
    them the earlier rule applies (no scenario above 45 percent), so older beliefs reproduce."""
    reasons: list[str] = []
    if data_stale:
        reasons.append("market data is stale")
    if evidence_ignored:
        reasons.append(
            f"evidence has no out-of-sample value at horizon {horizon}; the belief is the base rate"
        )
    if calibration_failing:
        reasons.append("the production model is failing calibration for this horizon")
    if total_weight < MIN_TOTAL_WEIGHT:
        reasons.append(
            f"insufficient reliable evidence (weight {total_weight:.2f} < {MIN_TOTAL_WEIGHT})"
        )
    if prior is not None and track is not None:
        reasons.extend(
            track_reasons(
                {s.value: probabilities[s] for s in Scenario},
                {s.value: prior[s] for s in Scenario},
                horizon=horizon,
                track=track,
            )
        )
    else:
        leading = max(probabilities.values())
        if leading < MAX_PROBABILITY_FLOOR:
            reasons.append(f"no scenario above {MAX_PROBABILITY_FLOOR:.0%} (leader {leading:.0%})")
    limit = WIDTH80_LIMIT.get(horizon)
    if limit is not None and width80 > limit:
        reasons.append(f"80% range {width80:.3f} wider than {limit:.3f} for horizon {horizon}")
    return reasons
