"""Walk-forward evaluation of the baselines over a closes series (PHASE-03 §6.10).

At each issue index `t` the forecaster sees `closes[: t + 1]` only; the outcome is the close
`h` sessions later. Scores are collected per forecast so coverage and CRPS can be aggregated by
horizon, regime, or any other grouping the Auditor needs.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from stocksense_quant.baselines import ewma_normal_quantiles, random_walk_quantiles
from stocksense_quant.features import log_returns
from stocksense_quant.metrics import ForecastScore, empirical_coverage, score_forecast
from stocksense_quant.volatility import garch_normal_quantiles

Forecaster = Callable[[Sequence[float], int, Sequence[float]], Mapping[float, float]]

INTERVAL_LEVELS: Mapping[str, tuple[float, float]] = {
    "50": (0.25, 0.75),
    "80": (0.10, 0.90),
    "90": (0.05, 0.95),
}
DEFAULT_TAUS: tuple[float, ...] = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


@dataclass(frozen=True)
class WalkForwardResult:
    issued: int
    scores: tuple[ForecastScore, ...]

    def coverage(self, label: str) -> float:
        return empirical_coverage([s.hits[label] for s in self.scores])

    def mean_crps(self) -> float:
        return sum(s.crps for s in self.scores) / len(self.scores)


def random_walk_forecaster(
    returns: Sequence[float], horizon: int, taus: Sequence[float]
) -> Mapping[float, float]:
    return random_walk_quantiles(returns, horizon, taus)


def ewma_normal_forecaster(
    returns: Sequence[float], horizon: int, taus: Sequence[float]
) -> Mapping[float, float]:
    return ewma_normal_quantiles(returns, horizon, taus)


def garch_normal_forecaster(
    returns: Sequence[float], horizon: int, taus: Sequence[float]
) -> Mapping[float, float]:
    return garch_normal_quantiles(returns, horizon, taus)


def run_walk_forward(
    closes: Sequence[float],
    horizon: int,
    forecaster: Forecaster,
    *,
    min_history: int = 60,
    taus: Sequence[float] = DEFAULT_TAUS,
) -> WalkForwardResult:
    """Issue a forecast at every point with enough history and score it at maturity.

    Forecasts whose outcome would fall past the end of the series are not issued.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    all_returns = log_returns(closes)
    scores: list[ForecastScore] = []
    last_issue = len(closes) - 1 - horizon
    for t in range(min_history, last_issue + 1):
        history = all_returns[:t]
        quantiles = forecaster(history, horizon, taus)
        # Outcome is the h-session log return from close t to close t + horizon.
        outcome = _horizon_log_return(closes, t, horizon)
        scores.append(score_forecast(outcome, quantiles, INTERVAL_LEVELS))
    return WalkForwardResult(issued=len(scores), scores=tuple(scores))


def _horizon_log_return(closes: Sequence[float], t: int, horizon: int) -> float:
    return math.log(closes[t + horizon] / closes[t])
