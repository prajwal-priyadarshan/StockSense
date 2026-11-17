import math

import numpy as np
import pytest
from stocksense_quant.quantile_gbm import (
    MIN_FEATURE_HISTORY,
    enforce_non_crossing,
    feature_vector,
    fit_gbm_quantiles,
    training_rows,
    walk_forward_gbm,
)


def _random_walk_closes(n: int, seed: int, drift: float = 0.0) -> list[float]:
    rng = np.random.default_rng(seed)
    rets = rng.normal(drift, 0.01, size=n)
    return [100.0 * math.exp(float(np.sum(rets[: i + 1]))) for i in range(n)]


def test_feature_vector_is_none_until_history_is_long_enough() -> None:
    closes = _random_walk_closes(60, seed=1)
    assert feature_vector(closes, MIN_FEATURE_HISTORY - 2) is None
    vector = feature_vector(closes, 40)
    assert vector is not None
    assert len(vector) == 5


def test_training_rows_ignore_prices_at_or_after_the_cutoff() -> None:
    closes = _random_walk_closes(200, seed=2)
    cutoff = 120
    original_x, original_y = training_rows({"A": closes}, horizon=5, cutoff=cutoff)

    # The close at the cut-off is known when issuing there, so only prices strictly after it may
    # be rewritten. Everything the training rows read must be unchanged.
    tampered = closes[: cutoff + 1] + [1_000_000.0] * (len(closes) - cutoff - 1)
    tampered_x, tampered_y = training_rows({"A": tampered}, horizon=5, cutoff=cutoff)

    np.testing.assert_array_equal(original_x, tampered_x)
    np.testing.assert_array_equal(original_y, tampered_y)


def test_training_rows_raise_when_no_outcome_has_matured() -> None:
    with pytest.raises(ValueError, match="no training rows"):
        training_rows({"A": _random_walk_closes(40, seed=3)}, horizon=5, cutoff=MIN_FEATURE_HISTORY)


def test_enforce_non_crossing_sorts_values_into_level_order() -> None:
    crossed = {0.05: 0.02, 0.10: -0.01, 0.50: 0.00, 0.90: -0.03}
    fixed = enforce_non_crossing(crossed)
    assert list(fixed) == [0.05, 0.10, 0.50, 0.90]
    values = list(fixed.values())
    assert values == sorted(values)
    assert sorted(values) == sorted(crossed.values())


def test_fitted_quantiles_never_cross_and_track_the_median() -> None:
    rng = np.random.default_rng(4)
    X = rng.normal(size=(800, 5))
    y = 0.5 * X[:, 0] + rng.normal(scale=0.2, size=800)
    model = fit_gbm_quantiles(X, y, horizon=5, taus=(0.1, 0.5, 0.9))

    preds = model.predict_matrix(X[:50])
    assert preds.shape == (50, 3)
    assert np.all(np.diff(preds, axis=1) >= 0)

    # Median prediction should correlate strongly with the true linear signal.
    corr = np.corrcoef(preds[:, 1], 0.5 * X[:50, 0])[0, 1]
    assert corr > 0.8


def test_walk_forward_gbm_is_deterministic_and_issues_forecasts() -> None:
    series = {
        "A": _random_walk_closes(300, seed=5),
        "B": _random_walk_closes(300, seed=6, drift=0.001),
    }
    first = walk_forward_gbm(series, horizon=5, min_history=100, refit_every=50)
    second = walk_forward_gbm(series, horizon=5, min_history=100, refit_every=50)

    assert first.issued > 0
    assert first.issued == second.issued
    assert first.mean_crps() == pytest.approx(second.mean_crps())


def test_walk_forward_gbm_rejects_non_positive_horizon() -> None:
    with pytest.raises(ValueError, match="horizon"):
        walk_forward_gbm({"A": _random_walk_closes(200, seed=7)}, horizon=0)
