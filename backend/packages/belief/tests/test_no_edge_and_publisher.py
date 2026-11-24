from stocksense_belief.no_edge import MIN_TOTAL_WEIGHT, no_edge_reasons
from stocksense_belief.publisher import BeliefPublisher
from stocksense_domain import Scenario

CLEAR = {Scenario.RERATE: 0.7, Scenario.RANGE: 0.2, Scenario.DERATE: 0.1}
UNCLEAR = {Scenario.RERATE: 0.36, Scenario.RANGE: 0.34, Scenario.DERATE: 0.30}


def test_a_clear_belief_with_good_data_has_no_reasons() -> None:
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.05,
        total_weight=2.0,
        calibration_failing=False,
        data_stale=False,
    )
    assert reasons == []


def test_no_scenario_above_the_floor_is_no_edge() -> None:
    reasons = no_edge_reasons(
        UNCLEAR,
        horizon=5,
        width80=0.05,
        total_weight=2.0,
        calibration_failing=False,
        data_stale=False,
    )
    assert any("no scenario above" in r for r in reasons)


def test_stale_data_and_failing_calibration_are_each_reported() -> None:
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.05,
        total_weight=2.0,
        calibration_failing=True,
        data_stale=True,
    )
    assert "market data is stale" in reasons
    assert any("failing calibration" in r for r in reasons)


def test_thin_evidence_is_no_edge() -> None:
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.05,
        total_weight=MIN_TOTAL_WEIGHT - 0.1,
        calibration_failing=False,
        data_stale=False,
    )
    assert any("insufficient reliable evidence" in r for r in reasons)


def test_a_horizon_whose_evidence_is_ignored_is_no_edge() -> None:
    # tau = 0 means the fit found no out-of-sample value in the evidence, so the belief is just
    # the base rate and says nothing about this stock.
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.05,
        total_weight=2.0,
        calibration_failing=False,
        data_stale=False,
        evidence_ignored=True,
    )
    assert any("no out-of-sample value" in r for r in reasons)


def test_evidence_that_is_used_adds_no_such_reason() -> None:
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.05,
        total_weight=2.0,
        calibration_failing=False,
        data_stale=False,
        evidence_ignored=False,
    )
    assert reasons == []


def test_a_range_wider_than_the_horizon_limit_is_no_edge() -> None:
    reasons = no_edge_reasons(
        CLEAR,
        horizon=5,
        width80=0.50,
        total_weight=2.0,
        calibration_failing=False,
        data_stale=False,
    )
    assert any("wider than" in r for r in reasons)


def test_publisher_never_exceeds_one_publish_per_floor_under_a_flood() -> None:
    publisher = BeliefPublisher(min_interval_ms=5_000, floor_ms=1_000, materiality=0.05)
    published = 0
    for i in range(1_000):  # 1,000 updates in one second, each one materially different
        probs = {Scenario.RERATE: (i % 100) / 100, Scenario.RANGE: 0.5, Scenario.DERATE: 0.5}
        if publisher.offer(now_ms=i, probabilities=probs):
            published += 1
    assert published == 1  # only the first is allowed inside the 1 s floor


def test_material_change_publishes_once_the_floor_has_passed() -> None:
    publisher = BeliefPublisher(min_interval_ms=5_000, floor_ms=1_000, materiality=0.05)
    assert publisher.offer(0, CLEAR)
    assert not publisher.offer(500, UNCLEAR)  # material, but inside the floor
    assert publisher.offer(1_200, UNCLEAR)  # material and past the floor


def test_unchanged_belief_waits_for_the_full_interval() -> None:
    publisher = BeliefPublisher(min_interval_ms=5_000, floor_ms=1_000, materiality=0.05)
    assert publisher.offer(0, CLEAR)
    assert not publisher.offer(4_000, CLEAR)
    assert publisher.offer(5_000, CLEAR)


def test_floor_cannot_exceed_the_interval() -> None:
    import pytest

    with pytest.raises(ValueError, match="floor"):
        BeliefPublisher(min_interval_ms=500, floor_ms=1_000)
