"""Baseline forecasters (PHASE-03 §6.2). Every forecast the system issues is paired with these.

Inputs are log returns ordered oldest to newest. Each baseline uses only the values it is given,
so callers control point-in-time correctness by slicing history up to the issue time.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import NormalDist

_STANDARD_NORMAL = NormalDist()


def empirical_quantiles(sample: Sequence[float], taus: Sequence[float]) -> dict[float, float]:
    """Sample quantiles with linear interpolation between order statistics (numpy's default)."""
    if not sample:
        raise ValueError("empirical quantiles need at least one observation")
    ordered = sorted(sample)
    n = len(ordered)
    result: dict[float, float] = {}
    for tau in taus:
        _check_tau(tau)
        position = tau * (n - 1)
        low = math.floor(position)
        high = min(low + 1, n - 1)
        weight = position - low
        result[tau] = ordered[low] + weight * (ordered[high] - ordered[low])
    return result


def random_walk_quantiles(
    history_returns: Sequence[float], horizon: int, taus: Sequence[float]
) -> dict[float, float]:
    """Empirical quantiles of overlapping `horizon`-step log returns in the history.

    Summing consecutive one-step returns gives the horizon return. Needs at least `horizon`
    returns so that one overlapping window exists.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    if len(history_returns) < horizon:
        raise ValueError("history is shorter than the horizon")
    windows = [
        sum(history_returns[i : i + horizon]) for i in range(len(history_returns) - horizon + 1)
    ]
    return empirical_quantiles(windows, taus)


def ewma_variance(returns: Sequence[float], lam: float = 0.94, seed_window: int = 20) -> float:
    """One-step-ahead EWMA variance estimate.

    The recursion is seeded with the mean square of the first `seed_window` returns and then
    updated as sigma2_t = lam * sigma2_{t-1} + (1 - lam) * r_t^2 over the whole series.
    """
    if not 0.0 < lam < 1.0:
        raise ValueError("lam must be in (0, 1)")
    if len(returns) < 2:
        raise ValueError("EWMA variance needs at least two returns")
    seed = returns[: min(seed_window, len(returns))]
    variance = sum(r * r for r in seed) / len(seed)
    for r in returns[len(seed) :]:
        variance = lam * variance + (1.0 - lam) * r * r
    return variance


def ewma_normal_quantiles(
    returns: Sequence[float],
    horizon: int,
    taus: Sequence[float],
    lam: float = 0.94,
) -> dict[float, float]:
    """Zero-mean normal quantiles with horizon volatility sqrt(horizon) * EWMA daily sigma."""
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    sigma_h = math.sqrt(horizon * ewma_variance(returns, lam=lam))
    return {tau: _normal_quantile(tau, 0.0, sigma_h) for tau in taus}


def normal_quantiles(mu: float, sigma: float, taus: Sequence[float]) -> dict[float, float]:
    """Quantiles of N(mu, sigma^2)."""
    if sigma < 0.0:
        raise ValueError("sigma must be non-negative")
    return {tau: _normal_quantile(tau, mu, sigma) for tau in taus}


def _normal_quantile(tau: float, mu: float, sigma: float) -> float:
    _check_tau(tau)
    if sigma == 0.0:
        return mu
    return mu + sigma * _STANDARD_NORMAL.inv_cdf(tau)


def _check_tau(tau: float) -> None:
    if not 0.0 < tau < 1.0:
        raise ValueError(f"quantile level {tau} must be strictly between 0 and 1")
