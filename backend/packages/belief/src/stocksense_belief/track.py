"""Has a move of this size paid off before? (B9: what counts as an edge.)

A belief only says something when it moves away from the horizon's base rate. Moving is not
enough: on this project's own history, beliefs that moved six points or more at 5 and 20 sessions
scored worse than the base rate. So a move counts as an edge only when past beliefs that moved by
a similar amount, at the same horizon, beat the base rate on average.

The track record is fitted from resolved beliefs only (their outcomes are known), so it is point in
time like every other fit: a day's track never contains an outcome that matured after that day.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from stocksense_domain import Scenario

MIN_SHIFT = 0.02  # below two points away from the base rate the belief says nothing new
# Lower edges of the move buckets. A move is judged against past moves in the same bucket.
SHIFT_BUCKETS: tuple[float, ...] = (0.02, 0.04, 0.06, 0.10)
MIN_TRACK_CASES = 100  # fewer past cases than this is too few to judge
# Beliefs before this day keep the earlier rule (no scenario above 45 percent), so rebuilding a past
# day reproduces exactly what was stored for it.
EDGE_RULE_FROM = date(2026, 12, 3)


@dataclass(frozen=True)
class ShiftRecord:
    n: int
    mean_gain: float  # base-rate Brier minus belief Brier; positive means the move helped
    beat_rate: float  # share of cases where the belief scored better than the base rate


ShiftTrack = Mapping[tuple[int, int], ShiftRecord]  # (horizon, bucket index) -> record


@dataclass(frozen=True)
class ResolvedMove:
    horizon: int
    prior: Mapping[str, float]
    probabilities: Mapping[str, float]
    realised: str


def shift_of(probabilities: Mapping[str, float], prior: Mapping[str, float]) -> float:
    """The largest absolute move of any scenario away from its base rate."""
    return max(abs(probabilities[s.value] - prior[s.value]) for s in Scenario)


def bucket_of(shift: float) -> int | None:
    """The move bucket, or None for a move below MIN_SHIFT."""
    if shift < MIN_SHIFT:
        return None
    index = 0
    for i, lower in enumerate(SHIFT_BUCKETS):
        if shift >= lower:
            index = i
    return index


def bucket_label(index: int) -> str:
    lower = SHIFT_BUCKETS[index] * 100
    if index + 1 < len(SHIFT_BUCKETS):
        return f"{lower:.0f} to {SHIFT_BUCKETS[index + 1] * 100:.0f} pts"
    return f"{lower:.0f} pts or more"


def _brier(probabilities: Mapping[str, float], realised: str) -> float:
    return sum(
        (probabilities[s.value] - (1.0 if s.value == realised else 0.0)) ** 2 for s in Scenario
    )


def fit_shift_track(moves: Iterable[ResolvedMove]) -> dict[tuple[int, int], ShiftRecord]:
    gains: dict[tuple[int, int], list[float]] = {}
    for move in moves:
        bucket = bucket_of(shift_of(move.probabilities, move.prior))
        if bucket is None:
            continue
        gain = _brier(move.prior, move.realised) - _brier(move.probabilities, move.realised)
        gains.setdefault((move.horizon, bucket), []).append(gain)
    return {
        key: ShiftRecord(
            n=len(values),
            mean_gain=sum(values) / len(values),
            beat_rate=sum(1 for g in values if g > 0) / len(values),
        )
        for key, values in sorted(gains.items())
    }


def track_reasons(
    probabilities: Mapping[str, float],
    prior: Mapping[str, float],
    *,
    horizon: int,
    track: ShiftTrack,
) -> list[str]:
    """Why this move is not an edge, or [] when its size has paid off before."""
    shift = shift_of(probabilities, prior)
    bucket = bucket_of(shift)
    if bucket is None:
        return [
            f"the belief is within {MIN_SHIFT * 100:.0f} pts of the base rate "
            f"(largest move {shift * 100:.1f} pts)"
        ]
    record = track.get((horizon, bucket))
    label = bucket_label(bucket)
    if record is None or record.n < MIN_TRACK_CASES:
        seen = record.n if record else 0
        return [
            f"too few past moves of {label} at {horizon}d to judge "
            f"({seen} of {MIN_TRACK_CASES} needed)"
        ]
    if record.mean_gain <= 0:
        return [
            f"past moves of {label} at {horizon}d did not beat the base rate "
            f"(beat it in {record.beat_rate:.0%} of {record.n} cases)"
        ]
    return []
