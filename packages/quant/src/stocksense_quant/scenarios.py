"""Scenario labels and probabilities per ADR-0007.

With band `sigma_h` and threshold multiplier k (v1: k = 1.0):
  rerate: forward return >  +k * sigma_h
  range:  -k * sigma_h <= forward return <= +k * sigma_h
  derate: forward return <  -k * sigma_h
"""

from __future__ import annotations

from collections.abc import Sequence
from statistics import NormalDist

from stocksense_domain import Scenario

DEFAULT_K = 1.0
_STANDARD_NORMAL = NormalDist()


def scenario_label(forward_return: float, sigma_h: float, k: float = DEFAULT_K) -> Scenario:
    """Realised scenario for one forward return."""
    _check_band(sigma_h, k)
    band = k * sigma_h
    if forward_return > band:
        return Scenario.RERATE
    if forward_return < -band:
        return Scenario.DERATE
    return Scenario.RANGE


def scenario_probabilities_normal(
    mu: float, sigma_h: float, k: float = DEFAULT_K
) -> dict[Scenario, float]:
    """Scenario probabilities under a normal predictive distribution N(mu, sigma_h^2)."""
    _check_band(sigma_h, k)
    if sigma_h == 0.0:
        return _point_mass(scenario_label(mu, 0.0, k))
    band = k * sigma_h
    cdf_lower = _STANDARD_NORMAL.cdf((-band - mu) / sigma_h)
    cdf_upper = _STANDARD_NORMAL.cdf((band - mu) / sigma_h)
    # Range is a CDF difference, so it cannot go negative from floating-point cancellation.
    return {
        Scenario.RERATE: 1.0 - cdf_upper,
        Scenario.RANGE: cdf_upper - cdf_lower,
        Scenario.DERATE: cdf_lower,
    }


def scenario_probabilities_from_samples(
    samples: Sequence[float], sigma_h: float, k: float = DEFAULT_K
) -> dict[Scenario, float]:
    """Scenario probabilities from an empirical predictive sample."""
    if not samples:
        raise ValueError("at least one sample is required")
    counts = dict.fromkeys(Scenario, 0)
    for s in samples:
        counts[scenario_label(s, sigma_h, k)] += 1
    total = len(samples)
    return {scenario: count / total for scenario, count in counts.items()}


def _point_mass(label: Scenario) -> dict[Scenario, float]:
    return {scenario: (1.0 if scenario == label else 0.0) for scenario in Scenario}


def _check_band(sigma_h: float, k: float) -> None:
    if sigma_h < 0.0:
        raise ValueError("sigma_h must be non-negative")
    if k <= 0.0:
        raise ValueError("k must be positive")
