import math

import pytest
from stocksense_belief.reliability import (
    MAX_WEIGHT,
    ResolvedBelief,
    reliability_weights,
    source_gains,
)
from stocksense_belief.tempering import DEFAULT_TAU, MIN_RECORDS, TAU_GRID, fit_tempering
from stocksense_domain import Scenario

PRIOR = {Scenario.RERATE: 0.2, Scenario.RANGE: 0.6, Scenario.DERATE: 0.2}


def _record(realised: Scenario, helpful: bool) -> ResolvedBelief:
    """A belief whose technical source pushes toward RERATE. It is helpful when RERATE realised."""
    technical = {Scenario.RERATE: 1.5, Scenario.RANGE: 0.0, Scenario.DERATE: -1.5}
    if not helpful:
        technical = {s: -v for s, v in technical.items()}
    raw = dict(technical)
    return ResolvedBelief(
        realised=realised,
        prior=PRIOR,
        raw=raw,
        raw_by_source={"technical": technical},
        tau=1.0,
    )


def test_a_source_that_helps_has_a_positive_gain_and_one_that_hurts_a_negative_gain() -> None:
    helpful = [_record(Scenario.RERATE, helpful=True) for _ in range(20)]
    harmful = [_record(Scenario.RERATE, helpful=False) for _ in range(20)]
    assert min(source_gains(helpful, "technical")) > 0
    assert max(source_gains(harmful, "technical")) < 0


def test_a_helpful_source_gains_weight_and_a_harmful_one_loses_it() -> None:
    helpful = [_record(Scenario.RERATE, helpful=True) for _ in range(600)]
    harmful = [_record(Scenario.RERATE, helpful=False) for _ in range(600)]
    up = reliability_weights(helpful, ["technical"])["technical"]
    down = reliability_weights(harmful, ["technical"])["technical"]
    assert up > 1.0
    assert down < 1.0
    assert up <= MAX_WEIGHT


def test_a_source_with_no_history_keeps_its_prior_weight() -> None:
    assert reliability_weights([], ["quant"], prior_weight={"quant": 0.5}) == {"quant": 0.5}


def test_shrinkage_keeps_a_few_observations_close_to_the_prior() -> None:
    few = reliability_weights([_record(Scenario.RERATE, True)], ["technical"])["technical"]
    many = reliability_weights([_record(Scenario.RERATE, True) for _ in range(600)], ["technical"])[
        "technical"
    ]
    assert abs(few - 1.0) < abs(many - 1.0)


def test_tempering_defaults_when_there_is_too_little_history() -> None:
    assert fit_tempering([_record(Scenario.RERATE, True)] * (MIN_RECORDS - 1)) == DEFAULT_TAU


def test_tempering_grid_spans_a_sensible_range_and_contains_the_default() -> None:
    assert min(TAU_GRID) == pytest.approx(0.1)
    assert max(TAU_GRID) == pytest.approx(2.0)
    assert DEFAULT_TAU in TAU_GRID


def test_tempering_fit_returns_a_grid_value() -> None:
    records = [_record(Scenario.RERATE, True) for _ in range(MIN_RECORDS)]
    tau = fit_tempering(records)
    assert tau in TAU_GRID
    assert math.isfinite(tau)
