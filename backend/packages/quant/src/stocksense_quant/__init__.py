"""StockSense quant core: scoring metrics, baselines, conformal calibration and point-in-time
features for the uncertainty layer (PHASE-03)."""

from stocksense_quant.baselines import (
    empirical_quantiles,
    ewma_normal_quantiles,
    ewma_variance,
    normal_quantiles,
    random_walk_quantiles,
)
from stocksense_quant.calendar_math import add_trading_days, is_trading_day
from stocksense_quant.conformal import (
    conformal_interval,
    conformity_scores,
    split_conformal_adjustment,
)
from stocksense_quant.features import EodFeatures, features_at, log_returns
from stocksense_quant.metrics import (
    ForecastScore,
    brier_score,
    crps_from_quantiles,
    empirical_coverage,
    expected_calibration_error,
    interval_hit,
    pinball_loss,
    score_forecast,
)
from stocksense_quant.scenarios import (
    scenario_label,
    scenario_probabilities_from_samples,
    scenario_probabilities_normal,
)

__version__ = "0.1.0"

__all__ = [
    "EodFeatures",
    "ForecastScore",
    "add_trading_days",
    "brier_score",
    "conformal_interval",
    "conformity_scores",
    "crps_from_quantiles",
    "empirical_coverage",
    "empirical_quantiles",
    "expected_calibration_error",
    "ewma_normal_quantiles",
    "ewma_variance",
    "features_at",
    "interval_hit",
    "is_trading_day",
    "log_returns",
    "normal_quantiles",
    "pinball_loss",
    "random_walk_quantiles",
    "scenario_label",
    "scenario_probabilities_from_samples",
    "scenario_probabilities_normal",
    "score_forecast",
    "split_conformal_adjustment",
]
