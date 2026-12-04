import pytest
from stocksense_domain import Scenario
from stocksense_quant.comparison import (
    brier,
    calibration_error,
    newey_west_test,
    ranked_probability_score,
)

SURE_UP = {Scenario.DERATE: 0.0, Scenario.RANGE: 0.0, Scenario.RERATE: 1.0}


def test_scores_are_zero_when_certain_and_right_and_worst_when_two_scenarios_out() -> None:
    assert brier(SURE_UP, Scenario.RERATE) == 0.0
    assert brier(SURE_UP, Scenario.DERATE) == 2.0
    assert ranked_probability_score(SURE_UP, Scenario.DERATE) == 1.0
    assert ranked_probability_score(SURE_UP, Scenario.RANGE) == 0.5


def test_calibration_error_is_zero_when_stated_chances_come_true() -> None:
    assert calibration_error([SURE_UP, SURE_UP], [Scenario.RERATE] * 2) == 0.0


def test_a_steady_difference_is_significant_and_noise_around_zero_is_not() -> None:
    steady = newey_west_test([0.1, 0.11, 0.09, 0.1] * 20, lag=5)
    noise = newey_west_test([0.1, -0.1] * 40, lag=1)
    assert steady.p < 0.001 and steady.days == 80
    assert noise.p > 0.5


def test_one_day_is_not_enough() -> None:
    with pytest.raises(ValueError, match="two days"):
        newey_west_test([0.1], lag=1)
