"""Issue and resolve end-of-day forecasts (PHASE-03 §6.7 and §6.8).

A forecast is the log-return distribution of the next `horizon` sessions from the close on the
issue date. It is produced by whichever model is in production for that horizon, and the
random-walk baseline is always recorded alongside it so the Auditor can compare them later.

Forecast ids are a hash of (symbol, issue date, horizon, model), so issuing the same day twice
produces the same row and replays produce identical forecasts (PHASE-03 §9).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from statistics import NormalDist

from stocksense_domain import Scenario

from stocksense_quant.calendar_math import add_trading_days
from stocksense_quant.evaluation import BASELINES
from stocksense_quant.features import log_returns
from stocksense_quant.metrics import ForecastScore, score_forecast
from stocksense_quant.quantile_gbm import enforce_non_crossing
from stocksense_quant.scenarios import (
    DEFAULT_K,
    scenario_label,
    scenario_probabilities_normal,
)
from stocksense_quant.walk_forward import DEFAULT_TAUS, INTERVAL_LEVELS, random_walk_forecaster

_NORMAL = NormalDist()
_Z90 = _NORMAL.inv_cdf(0.90)
_PROBABILITY_FLOOR = 1e-12  # keeps the log score finite when the realised scenario had zero mass


@dataclass(frozen=True)
class IssuedForecast:
    forecast_id: str
    symbol: str
    model: str
    horizon: int
    issue_date: date
    maturity_date: date
    issue_close: float
    quantiles: Mapping[float, float]
    baseline_quantiles: Mapping[float, float]
    scenario_probs: Mapping[Scenario, float]
    sigma_h: float


@dataclass(frozen=True)
class ResolvedForecast:
    forecast_id: str
    realised_return: float
    realised_scenario: Scenario
    score: ForecastScore
    brier: float
    log_score: float


def forecast_id_for(symbol: str, issue_date: date, horizon: int, model: str) -> str:
    key = f"{symbol}|{issue_date.isoformat()}|{horizon}|{model}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def production_models() -> tuple[str, ...]:
    """Model names that can issue a forecast in-process. The gradient-boosted model needs the
    whole universe's history, so it is issued by the batch job and not listed here."""
    return tuple(BASELINES)


def scenario_probabilities(
    quantiles: Mapping[float, float], k: float = DEFAULT_K
) -> tuple[Mapping[Scenario, float], float]:
    """Scenario probabilities and the horizon sigma implied by a quantile set.

    Sigma is backed out of the 10%-90% spread assuming a normal shape. For the normal baselines
    that is exact. For the empirical random walk it is an approximation, and the report says so.
    """
    mu = quantiles[0.5]
    sigma_h = max((quantiles[0.9] - quantiles[0.1]) / (2 * _Z90), 0.0)
    return scenario_probabilities_normal(mu, sigma_h, k), sigma_h


def issue_forecast(
    symbol: str,
    closes: Sequence[float],
    issue_date: date,
    horizon: int,
    model: str,
    holidays: frozenset[date],
    taus: Sequence[float] = DEFAULT_TAUS,
) -> IssuedForecast:
    """Issue a forecast from `closes`, whose last element is the close on `issue_date`."""
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    if model not in BASELINES:
        raise ValueError(f"model {model!r} cannot be issued in-process")
    if len(closes) < 2:
        raise ValueError("need at least two closes to issue a forecast")

    returns = log_returns(closes)
    quantiles = enforce_non_crossing(dict(BASELINES[model](returns, horizon, taus)))
    baseline = enforce_non_crossing(dict(random_walk_forecaster(returns, horizon, taus)))
    probs, sigma_h = scenario_probabilities(quantiles)
    return IssuedForecast(
        forecast_id=forecast_id_for(symbol, issue_date, horizon, model),
        symbol=symbol,
        model=model,
        horizon=horizon,
        issue_date=issue_date,
        maturity_date=add_trading_days(issue_date, horizon, holidays),
        issue_close=closes[-1],
        quantiles=quantiles,
        baseline_quantiles=baseline,
        scenario_probs=probs,
        sigma_h=sigma_h,
    )


def multiclass_brier(probabilities: Mapping[Scenario, float], realised: Scenario) -> float:
    """Sum over classes of (p - o)^2, where o is 1 for the realised class and 0 otherwise."""
    return sum(
        (probabilities[label] - (1.0 if label is realised else 0.0)) ** 2 for label in Scenario
    )


def resolve_forecast(issued: IssuedForecast, maturity_close: float) -> ResolvedForecast:
    """Score an issued forecast against the close on its maturity date."""
    realised = math.log(maturity_close / issued.issue_close)
    score = score_forecast(realised, issued.quantiles, INTERVAL_LEVELS)
    label = scenario_label(realised, issued.sigma_h)
    p_realised = max(issued.scenario_probs[label], _PROBABILITY_FLOOR)
    return ResolvedForecast(
        forecast_id=issued.forecast_id,
        realised_return=realised,
        realised_scenario=label,
        score=score,
        brier=multiclass_brier(issued.scenario_probs, label),
        log_score=-math.log(p_realised),
    )
