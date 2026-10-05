"""Conformal calibration of quantile forecasts (PHASE-03 §6.6, EOD split variant).

Conformalised quantile regression (CQR): the nonconformity score of a calibration point is how far
its outcome falls outside the predicted interval. The finite-sample quantile of those scores,
applied symmetrically to the interval, gives marginal coverage of at least 1 - alpha under
exchangeability. The adaptive intraday variant (V13) is handled separately.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def conformity_scores(
    outcomes: Sequence[float], lowers: Sequence[float], uppers: Sequence[float]
) -> list[float]:
    """CQR score per point: max(lower - y, y - upper). Negative means inside the interval."""
    if not len(outcomes) == len(lowers) == len(uppers):
        raise ValueError("outcomes, lowers and uppers must have the same length")
    return [max(lo - y, y - hi) for y, lo, hi in zip(outcomes, lowers, uppers, strict=True)]


def split_conformal_adjustment(scores: Sequence[float], alpha: float) -> float:
    """Finite-sample corrected (1 - alpha) quantile of the calibration scores.

    Returns +inf when the calibration set is too small to certify the requested coverage, so the
    caller gets an infinite interval rather than a silently under-covered one.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not scores:
        raise ValueError("calibration needs at least one score")
    n = len(scores)
    rank = math.ceil((n + 1) * (1.0 - alpha))
    if rank > n:
        return math.inf
    return sorted(scores)[rank - 1]


def conformal_interval(lower: float, upper: float, adjustment: float) -> tuple[float, float]:
    """Widen (or narrow, for a negative adjustment) a predicted interval by the adjustment."""
    if lower > upper:
        raise ValueError(f"lower bound {lower} exceeds upper bound {upper}")
    return lower - adjustment, upper + adjustment
