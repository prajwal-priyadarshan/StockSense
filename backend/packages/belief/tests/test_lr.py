from datetime import date

from stocksense_belief.lr import ALPHA, LabelledSession, fit_lr_table
from stocksense_domain import Scenario

FITTED = date(2026, 10, 1)


def _sessions(n_key: int, n_other: int, key_label: Scenario, other_label: Scenario, h: int = 5):
    out = [LabelledSession(("x:strong",), h, key_label) for _ in range(n_key)]
    out += [LabelledSession((), h, other_label) for _ in range(n_other)]
    return out


def test_base_rates_are_the_unconditional_frequencies() -> None:
    table = fit_lr_table(
        _sessions(40, 60, Scenario.RERATE, Scenario.RANGE), version="t", fitted_through=FITTED
    )
    rates = table.base_rates[5]
    # Laplace-smoothed: (count + 1) / (n + 3), so 40/100 becomes 41/103.
    assert rates[Scenario.RERATE] == 41 / 103
    assert rates[Scenario.RANGE] == 61 / 103
    assert abs(sum(rates.values()) - 1.0) < 1e-12


def test_a_scenario_that_never_occurs_keeps_a_positive_base_rate() -> None:
    table = fit_lr_table(
        _sessions(40, 60, Scenario.RERATE, Scenario.RANGE), version="t", fitted_through=FITTED
    )
    assert table.base_rates[5][Scenario.DERATE] > 0


def test_a_key_that_precedes_a_scenario_gets_a_likelihood_ratio_above_one() -> None:
    table = fit_lr_table(
        _sessions(200, 800, Scenario.RERATE, Scenario.RANGE), version="t", fitted_through=FITTED
    )
    ratios = table.likelihood_ratios("x:strong", 5)
    assert ratios[Scenario.RERATE] > 1.0
    assert table.observations("x:strong", 5) == 200


def test_under_sampled_keys_are_ignored() -> None:
    table = fit_lr_table(
        _sessions(5, 500, Scenario.RERATE, Scenario.RANGE), version="t", fitted_through=FITTED
    )
    assert all(v == 1.0 for v in table.likelihood_ratios("x:strong", 5).values())
    assert table.observations("x:strong", 5) == 5


def test_shrinkage_pulls_small_samples_closer_to_one() -> None:
    small = fit_lr_table(
        _sessions(40, 960, Scenario.RERATE, Scenario.RANGE), version="s", fitted_through=FITTED
    )
    large = fit_lr_table(
        _sessions(400, 9600, Scenario.RERATE, Scenario.RANGE), version="l", fitted_through=FITTED
    )
    # Same conditional frequency, so the larger sample must have the stronger ratio.
    assert abs(small.likelihood_ratios("x:strong", 5)[Scenario.RERATE] - 1) < abs(
        large.likelihood_ratios("x:strong", 5)[Scenario.RERATE] - 1
    )
    assert ALPHA > 0


def test_unknown_key_or_horizon_returns_unit_ratios() -> None:
    table = fit_lr_table(
        _sessions(100, 100, Scenario.RERATE, Scenario.RANGE), version="t", fitted_through=FITTED
    )
    assert table.likelihood_ratios("never:seen", 5) == {s: 1.0 for s in Scenario}
    assert table.likelihood_ratios("x:strong", 20) == {s: 1.0 for s in Scenario}
