from stocksense_quant.auditor import reliability_bins


def _outcome(up: float, realised: str, horizon: int = 5):  # type: ignore[no-untyped-def]
    probs = {"rerate": up, "range": 1.0 - up - 0.1, "derate": 0.1}
    return (horizon, probs, realised)


def test_what_was_said_is_set_against_how_often_it_happened() -> None:
    outcomes = [_outcome(0.22, "rerate")] + [_outcome(0.24, "range") for _ in range(3)]
    bins = reliability_bins(outcomes)
    (up,) = [b for b in bins if b.scenario == "rerate"]
    assert (up.horizon, up.lower, up.n) == (5, 0.2, 4)
    assert up.observed == 0.25 and abs(up.predicted - 0.235) < 1e-9


def test_certainty_belongs_to_the_top_bin_and_empty_bins_are_left_out() -> None:
    bins = reliability_bins([(1, {"rerate": 1.0, "range": 0.0, "derate": 0.0}, "rerate")])
    assert {(b.scenario, b.lower, b.observed) for b in bins} == {
        ("rerate", 0.9, 1.0), ("range", 0.0, 0.0), ("derate", 0.0, 0.0),
    }  # fmt: skip
