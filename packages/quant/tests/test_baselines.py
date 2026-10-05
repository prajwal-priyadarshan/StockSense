import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from stocksense_quant import (
    empirical_quantiles,
    ewma_normal_quantiles,
    ewma_variance,
    normal_quantiles,
    random_walk_quantiles,
)


def test_empirical_quantiles_interpolate_linearly() -> None:
    sample = [1.0, 2.0, 3.0, 4.0, 5.0]
    result = empirical_quantiles(sample, [0.25, 0.5, 0.1, 0.05, 0.95])
    assert result[0.25] == pytest.approx(2.0)
    assert result[0.5] == pytest.approx(3.0)
    assert result[0.1] == pytest.approx(1.4)  # position 0.4 between 1 and 2
    assert result[0.05] == pytest.approx(1.2)  # position 0.2 between 1 and 2
    assert result[0.95] == pytest.approx(4.8)  # position 3.8 between 4 and 5


def test_random_walk_uses_overlapping_horizon_sums() -> None:
    returns = [0.01] * 10
    result = random_walk_quantiles(returns, horizon=2, taus=[0.1, 0.5, 0.9])
    assert all(v == pytest.approx(0.02) for v in result.values())


def test_random_walk_needs_enough_history() -> None:
    with pytest.raises(ValueError):
        random_walk_quantiles([0.01], horizon=2, taus=[0.5])


def test_ewma_variance_of_constant_returns_is_square() -> None:
    assert ewma_variance([0.02] * 30) == pytest.approx(0.02**2)


def test_ewma_recursion_matches_hand_computation() -> None:
    # seed_window=20 over 2 returns: seed = mean(0.1^2, 0.2^2) = 0.025.
    # One update: 0.94 * 0.025 + 0.06 * 0.3^2 = 0.0235 + 0.0054 = 0.0289.
    assert ewma_variance([0.1, 0.2, 0.3], lam=0.94, seed_window=2) == pytest.approx(0.0289)


def test_ewma_normal_scales_by_sqrt_horizon() -> None:
    returns = [0.01] * 30
    median = ewma_normal_quantiles(returns, horizon=4, taus=[0.5])[0.5]
    upper = ewma_normal_quantiles(returns, horizon=4, taus=[0.975])[0.975]
    assert median == pytest.approx(0.0)
    assert upper == pytest.approx(1.959964 * 0.01 * math.sqrt(4), rel=1e-5)


def test_normal_quantiles_standard_values() -> None:
    result = normal_quantiles(0.0, 1.0, [0.5, 0.8413447])
    assert result[0.5] == pytest.approx(0.0)
    assert result[0.8413447] == pytest.approx(1.0, abs=1e-5)


@given(
    returns=st.lists(st.floats(-0.2, 0.2, allow_nan=False), min_size=2, max_size=200),
    horizon=st.integers(1, 10),
)
def test_baseline_quantiles_are_non_decreasing(returns: list[float], horizon: int) -> None:
    taus = [0.05, 0.25, 0.5, 0.75, 0.95]
    if len(returns) >= horizon:
        rw = random_walk_quantiles(returns, horizon, taus)
        values = [rw[t] for t in taus]
        assert values == sorted(values)
    ew = ewma_normal_quantiles(returns, horizon, taus)
    values = [ew[t] for t in taus]
    assert values == sorted(values)
