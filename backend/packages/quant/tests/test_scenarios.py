import pytest
from hypothesis import given
from hypothesis import strategies as st
from stocksense_domain import Scenario
from stocksense_quant import (
    scenario_label,
    scenario_probabilities_from_samples,
    scenario_probabilities_normal,
)


def test_labels_follow_adr_0007_boundaries() -> None:
    # Band is k * sigma_h = 1 * 0.02. Exactly on the band is still "range".
    assert scenario_label(0.03, 0.02) is Scenario.RERATE
    assert scenario_label(0.02, 0.02) is Scenario.RANGE
    assert scenario_label(-0.02, 0.02) is Scenario.RANGE
    assert scenario_label(-0.03, 0.02) is Scenario.DERATE


def test_normal_probabilities_standard_values() -> None:
    probs = scenario_probabilities_normal(mu=0.0, sigma_h=1.0)
    assert probs[Scenario.RERATE] == pytest.approx(0.158655, abs=1e-5)
    assert probs[Scenario.DERATE] == pytest.approx(0.158655, abs=1e-5)
    assert probs[Scenario.RANGE] == pytest.approx(0.682689, abs=1e-5)


def test_zero_sigma_is_a_point_mass() -> None:
    probs = scenario_probabilities_normal(mu=0.5, sigma_h=0.0)
    assert probs[Scenario.RERATE] == 1.0
    assert probs[Scenario.RANGE] == 0.0


def test_sample_probabilities_hand_count() -> None:
    # Band is 0.1: 0.2 and 0.5 are rerate, 0.0 is range, -0.2 is derate.
    samples = [0.2, 0.0, -0.2, 0.5]
    probs = scenario_probabilities_from_samples(samples, sigma_h=0.1)
    assert probs == {Scenario.RERATE: 0.5, Scenario.RANGE: 0.25, Scenario.DERATE: 0.25}


@given(
    mu=st.floats(-0.5, 0.5, allow_nan=False),
    sigma=st.floats(0.0, 0.5, allow_nan=False),
    k=st.floats(0.1, 3.0),
)
def test_normal_probabilities_are_a_distribution(mu: float, sigma: float, k: float) -> None:
    probs = scenario_probabilities_normal(mu, sigma, k)
    assert sum(probs.values()) == pytest.approx(1.0, abs=1e-9)
    assert all(0.0 <= p <= 1.0 + 1e-12 for p in probs.values())
