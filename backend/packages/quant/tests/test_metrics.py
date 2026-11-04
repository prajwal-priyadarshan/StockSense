import pytest
from hypothesis import given
from hypothesis import strategies as st
from stocksense_quant import (
    brier_score,
    crps_from_quantiles,
    empirical_coverage,
    expected_calibration_error,
    interval_hit,
    pinball_loss,
    score_forecast,
)


def test_pinball_loss_hand_values() -> None:
    assert pinball_loss(1.0, 0.0, 0.9) == pytest.approx(0.9)  # under-predicted: tau * diff
    assert pinball_loss(0.0, 1.0, 0.9) == pytest.approx(0.1)  # over-predicted: (1 - tau) * |diff|
    assert pinball_loss(2.0, 2.0, 0.5) == 0.0


def test_pinball_loss_rejects_invalid_level() -> None:
    with pytest.raises(ValueError):
        pinball_loss(0.0, 0.0, 1.0)


def test_crps_point_mass_matches_closed_form() -> None:
    # A point mass at 0 has CRPS |y - 0|. With a single median quantile of 0, the approximation
    # 2 * pinball(y, 0, 0.5) = |y| is exact.
    assert crps_from_quantiles(0.0, {0.5: 0.0}) == pytest.approx(0.0)
    assert crps_from_quantiles(1.0, {0.5: 0.0}) == pytest.approx(1.0)
    assert crps_from_quantiles(-2.0, {0.5: 0.0}) == pytest.approx(2.0)


def test_interval_hit_is_inclusive_and_rejects_inverted_bounds() -> None:
    assert interval_hit(1.0, 1.0, 2.0)
    assert interval_hit(2.0, 1.0, 2.0)
    assert not interval_hit(2.1, 1.0, 2.0)
    with pytest.raises(ValueError):
        interval_hit(0.0, 2.0, 1.0)


def test_empirical_coverage() -> None:
    assert empirical_coverage([True, True, False, True]) == 0.75
    with pytest.raises(ValueError):
        empirical_coverage([])


def test_brier_score_hand_value() -> None:
    assert brier_score(0.7, True) == pytest.approx(0.09)
    assert brier_score(0.7, False) == pytest.approx(0.49)


def test_ece_hand_value() -> None:
    # Bin 9 holds two 0.9 forecasts with 1 of 2 hits: |0.9 - 0.5| weighted 2/4 = 0.2.
    # Bin 1 holds two 0.1 forecasts with 0 hits: |0.1 - 0.0| weighted 2/4 = 0.05.
    ece = expected_calibration_error([0.9, 0.9, 0.1, 0.1], [True, False, False, False])
    assert ece == pytest.approx(0.25)


def test_score_forecast_flags_hits_and_widths() -> None:
    quantiles = {0.1: -1.0, 0.25: -0.5, 0.5: 0.0, 0.75: 0.5, 0.9: 1.0}
    intervals = {"50": (0.25, 0.75), "80": (0.1, 0.9)}
    score = score_forecast(0.8, quantiles, intervals)
    assert score.hits == {"50": False, "80": True}
    assert score.widths == {"50": pytest.approx(1.0), "80": pytest.approx(2.0)}
    assert score.pinball[0.5] == pytest.approx(0.5 * 0.8)


def test_score_forecast_requires_interval_levels() -> None:
    with pytest.raises(ValueError):
        score_forecast(0.0, {0.5: 0.0}, {"80": (0.1, 0.9)})


@given(
    y=st.floats(-10, 10, allow_nan=False),
    q=st.floats(-10, 10, allow_nan=False),
    tau=st.floats(0.01, 0.99),
)
def test_pinball_loss_is_non_negative(y: float, q: float, tau: float) -> None:
    assert pinball_loss(y, q, tau) >= 0.0


@given(
    y=st.floats(-10, 10, allow_nan=False),
    probabilities=st.lists(st.floats(0, 1), min_size=1, max_size=50),
)
def test_ece_is_bounded(y: float, probabilities: list[float]) -> None:
    outcomes = [p > 0.5 for p in probabilities]
    ece = expected_calibration_error(probabilities, outcomes)
    assert 0.0 <= ece <= 1.0
