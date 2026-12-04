"""Scoring several probability forecasts of the same outcomes against each other (plan section
10). Outcomes are the three scenarios in order, from de-rating to re-rating.

Stocks on one day move together and outcomes over several sessions overlap, so a difference
between two forecasters is tested on its daily means, with a Newey-West variance.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist

from stocksense_domain import Scenario

from stocksense_quant.metrics import expected_calibration_error

ORDER: tuple[Scenario, ...] = (Scenario.DERATE, Scenario.RANGE, Scenario.RERATE)
Probabilities = Mapping[Scenario, float]


def brier(probs: Probabilities, realised: Scenario) -> float:
    """Squared error summed over the three scenarios: 0 is perfect, 2 is certain and wrong."""
    return sum((probs[s] - (1.0 if s == realised else 0.0)) ** 2 for s in ORDER)


def ranked_probability_score(probs: Probabilities, realised: Scenario) -> float:
    """Like Brier on the cumulative probabilities, so that missing by one scenario costs less
    than missing by two."""
    said = happened = total = 0.0
    for scenario in ORDER[:-1]:
        said += probs[scenario]
        happened += 1.0 if scenario == realised else 0.0
        total += (said - happened) ** 2
    return total / (len(ORDER) - 1)


def calibration_error(forecasts: Sequence[Probabilities], realised: Sequence[Scenario]) -> float:
    """Expected calibration error of each scenario's probability, averaged over the three."""
    return sum(
        expected_calibration_error([f[s] for f in forecasts], [r == s for r in realised])
        for s in ORDER
    ) / len(ORDER)


@dataclass(frozen=True)
class DifferenceTest:
    mean: float  # mean daily difference
    t: float
    p: float  # two-sided, normal approximation
    days: int


def newey_west_test(daily: Sequence[float], lag: int) -> DifferenceTest:
    """Is the mean of a daily score difference zero? The variance allows for correlation between
    days up to `lag` apart (Diebold-Mariano with Bartlett weights)."""
    n = len(daily)
    if n < 2:
        raise ValueError("at least two days are needed")
    mean = sum(daily) / n
    centred = [d - mean for d in daily]
    variance = sum(c * c for c in centred) / n
    for k in range(1, min(lag, n - 1) + 1):
        covariance = sum(centred[i] * centred[i - k] for i in range(k, n)) / n
        variance += 2.0 * (1.0 - k / (lag + 1)) * covariance
    if variance <= 0.0:
        return DifferenceTest(mean, 0.0, 1.0, n)
    t = mean / math.sqrt(variance / n)
    return DifferenceTest(mean, t, 2.0 * (1.0 - NormalDist().cdf(abs(t))), n)
