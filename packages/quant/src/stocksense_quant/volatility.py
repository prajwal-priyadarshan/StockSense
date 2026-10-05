"""GARCH(1,1) volatility forecasts (PHASE-03 §6.3, TRD: EOD GARCH via `arch`).

`arch` is fitted on returns scaled to percent for numerical stability. Forecast variance is
converted back to decimal units before quantiles are built, so outputs match the other baselines.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import NormalDist

from arch import arch_model

from stocksense_quant.baselines import ewma_variance

PERCENT_SCALE = 100.0
MIN_GARCH_OBSERVATIONS = 100
_STANDARD_NORMAL = NormalDist()


def garch_horizon_variance(returns: Sequence[float], horizon: int) -> float:
    """Sum of GARCH(1,1) variance forecasts over the next `horizon` sessions, in decimal units.

    Raises when there are too few observations or the optimiser does not converge. Callers that
    need a fallback should catch the error and use the EWMA baseline explicitly.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    if len(returns) < MIN_GARCH_OBSERVATIONS:
        raise ValueError(f"GARCH needs at least {MIN_GARCH_OBSERVATIONS} returns")

    scaled = [r * PERCENT_SCALE for r in returns]
    fit = arch_model(scaled, mean="Zero", vol="GARCH", p=1, q=1, dist="normal", rescale=False).fit(
        disp="off"
    )
    if fit.convergence_flag != 0:
        raise RuntimeError("GARCH(1,1) fit did not converge")

    forecast = fit.forecast(horizon=horizon, reindex=False)
    total_pct_variance = float(forecast.variance.iloc[-1].sum())
    return total_pct_variance / PERCENT_SCALE**2


def garch_normal_quantiles(
    returns: Sequence[float], horizon: int, taus: Sequence[float]
) -> dict[float, float]:
    """Zero-mean normal quantiles using the GARCH horizon variance."""
    sigma_h = math.sqrt(garch_horizon_variance(returns, horizon))
    result: dict[float, float] = {}
    for tau in taus:
        if not 0.0 < tau < 1.0:
            raise ValueError(f"quantile level {tau} must be strictly between 0 and 1")
        result[tau] = sigma_h * _STANDARD_NORMAL.inv_cdf(tau)
    return result


def ewma_sigma_horizon(returns: Sequence[float], horizon: int, lam: float = 0.94) -> float:
    """Horizon volatility from the EWMA baseline, for comparison with GARCH."""
    return math.sqrt(horizon * ewma_variance(returns, lam=lam))
