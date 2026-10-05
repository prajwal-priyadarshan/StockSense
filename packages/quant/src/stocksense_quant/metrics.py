"""Forecast scoring metrics used by the Auditor (PHASE-03 §6.8, TRD §9.6).

All functions are pure. A forecast is a set of quantiles keyed by level tau in (0, 1); an
outcome is the realised value. Interval coverage is checked on the realised outcome only.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


def pinball_loss(y: float, q: float, tau: float) -> float:
    """Quantile (pinball) loss of predicting `q` for level `tau` when the outcome is `y`."""
    _check_tau(tau)
    diff = y - q
    return tau * diff if diff >= 0 else (tau - 1.0) * diff


def crps_from_quantiles(y: float, quantiles: Mapping[float, float]) -> float:
    """CRPS approximated from a quantile forecast.

    Uses the identity CRPS(F, y) = 2 * integral over tau in (0, 1) of the pinball loss, evaluated
    on the supplied levels with an equal-weight average. The approximation is exact in the limit
    of a dense, evenly spaced grid of levels.
    """
    if not quantiles:
        raise ValueError("at least one quantile is required")
    losses = [pinball_loss(y, q, tau) for tau, q in quantiles.items()]
    return 2.0 * sum(losses) / len(losses)


def interval_hit(y: float, lower: float, upper: float) -> bool:
    """True when the realised outcome lies inside the closed interval [lower, upper]."""
    if lower > upper:
        raise ValueError(f"lower bound {lower} exceeds upper bound {upper}")
    return lower <= y <= upper


def empirical_coverage(hits: Sequence[bool]) -> float:
    """Fraction of intervals that contained the realised outcome."""
    if not hits:
        raise ValueError("coverage needs at least one observation")
    return sum(hits) / len(hits)


def brier_score(probability: float, outcome: bool) -> float:
    """Squared error of a probability forecast for a binary outcome."""
    if not 0.0 <= probability <= 1.0:
        raise ValueError(f"probability {probability} is outside [0, 1]")
    return (probability - (1.0 if outcome else 0.0)) ** 2


def expected_calibration_error(
    probabilities: Sequence[float], outcomes: Sequence[bool], n_bins: int = 10
) -> float:
    """Equal-width binned ECE: bin-weighted |mean forecast - observed frequency|."""
    if len(probabilities) != len(outcomes):
        raise ValueError("probabilities and outcomes must have the same length")
    if not probabilities:
        raise ValueError("ECE needs at least one observation")
    if n_bins < 1:
        raise ValueError("n_bins must be at least 1")

    total = len(probabilities)
    bins: list[list[tuple[float, bool]]] = [[] for _ in range(n_bins)]
    for p, o in zip(probabilities, outcomes, strict=True):
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"probability {p} is outside [0, 1]")
        index = min(int(p * n_bins), n_bins - 1)
        bins[index].append((p, o))

    ece = 0.0
    for members in bins:
        if not members:
            continue
        mean_forecast = sum(p for p, _ in members) / len(members)
        observed = sum(1.0 for _, o in members if o) / len(members)
        ece += (len(members) / total) * abs(mean_forecast - observed)
    return ece


@dataclass(frozen=True)
class ForecastScore:
    """Scores for one resolved forecast."""

    outcome: float
    crps: float
    pinball: Mapping[float, float]
    hits: Mapping[str, bool]
    widths: Mapping[str, float]


def score_forecast(
    outcome: float,
    quantiles: Mapping[float, float],
    intervals: Mapping[str, tuple[float, float]],
) -> ForecastScore:
    """Score one forecast against its realised outcome.

    `intervals` maps a label such as "80" to the (lower, upper) quantile levels that bound it,
    for example {"80": (0.1, 0.9)}. Each named interval must be present in `quantiles`.
    """
    for label, (lo_tau, hi_tau) in intervals.items():
        if lo_tau not in quantiles or hi_tau not in quantiles:
            raise ValueError(f"interval {label} needs quantiles {lo_tau} and {hi_tau}")

    hits: dict[str, bool] = {}
    widths: dict[str, float] = {}
    for label, (lo_tau, hi_tau) in intervals.items():
        lower, upper = quantiles[lo_tau], quantiles[hi_tau]
        hits[label] = interval_hit(outcome, lower, upper)
        widths[label] = upper - lower

    return ForecastScore(
        outcome=outcome,
        crps=crps_from_quantiles(outcome, quantiles),
        pinball={tau: pinball_loss(outcome, q, tau) for tau, q in quantiles.items()},
        hits=hits,
        widths=widths,
    )


def _check_tau(tau: float) -> None:
    if not 0.0 < tau < 1.0 or math.isnan(tau):
        raise ValueError(f"quantile level {tau} must be strictly between 0 and 1")
