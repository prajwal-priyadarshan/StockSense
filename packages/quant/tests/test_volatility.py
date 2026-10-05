import math
import random

import pytest
from stocksense_quant import ewma_variance
from stocksense_quant.volatility import (
    ewma_sigma_horizon,
    garch_horizon_variance,
    garch_normal_quantiles,
)


def _returns(n: int, sigma: float, seed: int) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(0.0, sigma) for _ in range(n)]


def test_garch_horizon_variance_is_positive_and_scales_with_level() -> None:
    calm = garch_horizon_variance(_returns(600, 0.005, seed=1), horizon=5)
    wild = garch_horizon_variance(_returns(600, 0.03, seed=1), horizon=5)
    assert 0.0 < calm < wild


def test_garch_is_close_to_ewma_on_stationary_data() -> None:
    # On iid normal returns the true daily variance is sigma^2. Both estimators should land
    # within a factor of two of it, so they are at least in the same order of magnitude.
    rets = _returns(800, 0.01, seed=2)
    garch_daily = garch_horizon_variance(rets, horizon=1)
    ewma_daily = ewma_variance(rets)
    assert 0.5 * 1e-4 < garch_daily < 2.0 * 1e-4
    assert 0.5 * 1e-4 < ewma_daily < 2.0 * 1e-4


def test_garch_quantiles_are_symmetric_and_monotone() -> None:
    q = garch_normal_quantiles(_returns(300, 0.01, seed=3), horizon=3, taus=[0.1, 0.5, 0.9])
    assert q[0.5] == pytest.approx(0.0)
    assert q[0.1] == pytest.approx(-q[0.9])
    assert q[0.1] < q[0.5] < q[0.9]


def test_garch_requires_enough_history() -> None:
    with pytest.raises(ValueError):
        garch_horizon_variance([0.01] * 50, horizon=1)


def test_ewma_sigma_horizon_scales_with_sqrt_horizon() -> None:
    rets = [0.01] * 30
    assert ewma_sigma_horizon(rets, horizon=4) == pytest.approx(0.02)
    assert math.isclose(ewma_sigma_horizon(rets, horizon=1) * 2, ewma_sigma_horizon(rets, 4))
