from stocksense_belief.no_edge import no_edge_reasons
from stocksense_belief.track import (
    MIN_TRACK_CASES,
    ResolvedMove,
    ShiftRecord,
    bucket_of,
    fit_shift_track,
    shift_of,
    track_reasons,
)
from stocksense_domain import Scenario

PRIOR = {"rerate": 0.16, "range": 0.68, "derate": 0.16}
UP_5 = {"rerate": 0.21, "range": 0.63, "derate": 0.16}  # moved 5 points toward re-rating


def test_the_shift_is_the_largest_move_and_buckets_start_at_two_points() -> None:
    assert round(shift_of(UP_5, PRIOR), 6) == 0.05
    assert bucket_of(0.019) is None
    assert bucket_of(0.02) == 0 and bucket_of(0.05) == 1 and bucket_of(0.07) == 2
    assert bucket_of(0.5) == 3


def test_a_move_that_helped_before_has_a_positive_track() -> None:
    helped = [ResolvedMove(5, PRIOR, UP_5, "rerate")] * 3
    hurt = [ResolvedMove(5, PRIOR, UP_5, "range")]  # it moved away from what happened
    record = fit_shift_track(helped + hurt)[(5, 1)]
    assert record.n == 4 and record.beat_rate == 0.75 and record.mean_gain > 0


def test_small_moves_are_not_counted_in_the_track() -> None:
    assert fit_shift_track([ResolvedMove(1, PRIOR, PRIOR, "range")]) == {}


def test_a_move_is_an_edge_only_when_its_size_paid_off_often_enough() -> None:
    good = {(5, 1): ShiftRecord(MIN_TRACK_CASES, 0.003, 0.6)}
    bad = {(5, 1): ShiftRecord(MIN_TRACK_CASES, -0.02, 0.4)}
    few = {(5, 1): ShiftRecord(MIN_TRACK_CASES - 1, 0.01, 0.7)}
    assert track_reasons(UP_5, PRIOR, horizon=5, track=good) == []
    assert "did not beat the base rate" in track_reasons(UP_5, PRIOR, horizon=5, track=bad)[0]
    assert "too few past moves" in track_reasons(UP_5, PRIOR, horizon=5, track=few)[0]
    assert "within 2 pts" in track_reasons(PRIOR, PRIOR, horizon=5, track=good)[0]


def test_no_edge_uses_the_track_rule_when_given_and_the_old_floor_otherwise() -> None:
    probs = {Scenario(k): v for k, v in UP_5.items()}
    prior = {Scenario(k): v for k, v in PRIOR.items()}
    good = {(5, 1): ShiftRecord(MIN_TRACK_CASES, 0.003, 0.6)}
    common = {
        "horizon": 5,
        "width80": 0.05,
        "total_weight": 2.0,
        "calibration_failing": False,
        "data_stale": False,
    }
    # "Range" leads with 63 percent: the old rule calls that clear, the new one asks what moved.
    assert no_edge_reasons(probs, **common) == []
    assert no_edge_reasons(probs, prior=prior, track=good, **common) == []
    assert no_edge_reasons(prior, prior=prior, track=good, **common) != []
