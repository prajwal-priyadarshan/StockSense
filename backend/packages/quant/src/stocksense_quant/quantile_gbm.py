"""Primary return-distribution model: gradient-boosted quantile regression per horizon
(PHASE-03 §6.5, TRD §7 "Primary: quantile gradient-boosting models per horizon").

One model per quantile level, trained as a panel across symbols on point-in-time `eod_v1`
features. Quantiles are sorted after prediction so they never cross (§6.5.2).

Training rows use only issue points whose outcome is already known at the training cut-off, so
`walk_forward_gbm` never fits on the future of the point it forecasts.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from stocksense_quant.features import features_at
from stocksense_quant.metrics import ForecastScore, score_forecast
from stocksense_quant.walk_forward import DEFAULT_TAUS, INTERVAL_LEVELS, WalkForwardResult

MODEL_VERSION = "gbm_quantile_v1"
MIN_FEATURE_HISTORY = 21  # the longest eod_v1 window needs 20 returns plus the current close
RANDOM_STATE = 0  # fixed so refits, and therefore replays, are deterministic


def feature_vector(closes: Sequence[float], t: int) -> list[float] | None:
    """Model inputs at issue index `t`, or None while any feature is still undefined."""
    f = features_at(closes, t)
    values = [
        f.log_return_1d,
        f.log_return_5d,
        f.log_return_20d,
        f.realized_vol_20d,
        f.ewma_vol,
    ]
    if any(v is None for v in values):
        return None
    return [float(v) for v in values]  # type: ignore[arg-type]


def training_rows(
    series: Mapping[str, Sequence[float]], horizon: int, cutoff: int
) -> tuple[np.ndarray, np.ndarray]:
    """Panel rows (features, h-day log return) for every issue index whose outcome lands at or
    before `cutoff`. Nothing at or after `cutoff` is read for the labels."""
    xs: list[list[float]] = []
    ys: list[float] = []
    for closes in series.values():
        for s in range(MIN_FEATURE_HISTORY, cutoff - horizon + 1):
            x = feature_vector(closes, s)
            if x is None:
                continue
            xs.append(x)
            ys.append(math.log(closes[s + horizon] / closes[s]))
    if not xs:
        raise ValueError("no training rows before the cut-off")
    return np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)


@dataclass(frozen=True)
class GbmQuantileModel:
    horizon: int
    taus: tuple[float, ...]
    models: Mapping[float, HistGradientBoostingRegressor]
    version: str = MODEL_VERSION

    def predict(self, x: Sequence[float]) -> dict[float, float]:
        return dict(zip(self.taus, self.predict_matrix([x])[0].tolist(), strict=True))

    def predict_matrix(self, X: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
        """Quantiles for many rows at once, shape (rows, len(taus)), sorted within each row.
        One batched call per quantile level keeps walk-forward runs fast."""
        matrix = np.asarray(X, dtype=float)
        raw = np.column_stack([self.models[tau].predict(matrix) for tau in self.taus])
        return np.sort(raw, axis=1)


def fit_gbm_quantiles(
    X: np.ndarray, y: np.ndarray, horizon: int, taus: Sequence[float] = DEFAULT_TAUS
) -> GbmQuantileModel:
    models = {
        tau: HistGradientBoostingRegressor(
            loss="quantile",
            quantile=tau,
            max_iter=150,
            learning_rate=0.05,
            max_depth=3,
            min_samples_leaf=40,
            random_state=RANDOM_STATE,
        ).fit(X, y)
        for tau in taus
    }
    return GbmQuantileModel(horizon=horizon, taus=tuple(taus), models=models)


def enforce_non_crossing(quantiles: Mapping[float, float]) -> dict[float, float]:
    """Sort the quantile values into the order of their levels, so q(0.05) <= q(0.10) <= ..."""
    taus = sorted(quantiles)
    values = sorted(quantiles[tau] for tau in taus)
    return dict(zip(taus, values, strict=True))


def walk_forward_gbm(
    series: Mapping[str, Sequence[float]],
    horizon: int,
    *,
    min_history: int = 100,
    refit_every: int = 25,
    taus: Sequence[float] = DEFAULT_TAUS,
) -> WalkForwardResult:
    """Panel walk-forward over every symbol. Issue dates match `run_walk_forward` (t from
    `min_history` to the last index whose outcome exists) so scores are comparable with the
    baselines. The model is refit every `refit_every` issue dates on data known at that date."""
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    last_issue = max(len(c) for c in series.values()) - 1 - horizon
    scores: list[ForecastScore] = []
    model: GbmQuantileModel | None = None
    for t in range(min_history, last_issue + 1):
        if model is None or (t - min_history) % refit_every == 0:
            X, y = training_rows(series, horizon, cutoff=t)
            model = fit_gbm_quantiles(X, y, horizon, taus)
        rows: list[list[float]] = []
        outcomes: list[float] = []
        for closes in series.values():
            if t + horizon >= len(closes):
                continue
            x = feature_vector(closes, t)
            if x is None:
                continue
            rows.append(x)
            outcomes.append(math.log(closes[t + horizon] / closes[t]))
        if not rows:
            continue
        quantile_matrix = model.predict_matrix(rows)
        for outcome, row in zip(outcomes, quantile_matrix, strict=True):
            quantiles = dict(zip(model.taus, row.tolist(), strict=True))
            scores.append(score_forecast(outcome, quantiles, INTERVAL_LEVELS))
    return WalkForwardResult(issued=len(scores), scores=tuple(scores))
