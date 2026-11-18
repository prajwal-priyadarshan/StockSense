from stocksense_stream_engine.signals import check_range_expansion, check_volume_z_score


def test_volume_z_score_below_threshold_is_no_signal() -> None:
    assert check_volume_z_score(2.0, threshold=3.0, window="5m") is None


def test_volume_z_score_none_is_no_signal() -> None:
    assert check_volume_z_score(None, threshold=3.0, window="5m") is None


def test_volume_z_score_crossing_threshold_fires() -> None:
    crossing = check_volume_z_score(3.5, threshold=3.0, window="5m")
    assert crossing is not None
    assert crossing.signal_type == "volume_z_score"
    assert crossing.value == 3.5
    assert crossing.z_score == 3.5


def test_volume_z_score_negative_crossing_fires_via_abs() -> None:
    crossing = check_volume_z_score(-4.0, threshold=3.0, window="5m")
    assert crossing is not None
    assert crossing.value == -4.0


def test_range_expansion_below_threshold_is_no_signal() -> None:
    assert check_range_expansion(1.2, threshold=2.0, window="1m") is None


def test_range_expansion_crossing_threshold_fires() -> None:
    crossing = check_range_expansion(2.5, threshold=2.0, window="1m")
    assert crossing is not None
    assert crossing.signal_type == "range_expansion"
    assert crossing.z_score is None


# --- price structure (C-23) ---

from stocksense_stream_engine.signals import PriceStructure  # noqa: E402


def _feed(structure: PriceStructure, closes: list[float], spread: float = 0.2) -> list[str]:
    fired: list[str] = []
    for c in closes:
        fired += [s.signal_type for s in structure.update(c + spread, c - spread, c, None)]
    return fired


def test_a_breakout_fires_once_per_direction_not_on_every_bar_above_the_range() -> None:
    structure = PriceStructure(breakout_lookback=20, min_history=10)
    quiet = [100.0 + (0.1 if i % 2 else -0.1) for i in range(20)]

    def breakouts(closes: list[float]) -> list[str]:
        return [s for s in _feed(structure, closes) if s.startswith("breakout")]

    assert breakouts(quiet) == []  # nothing breaks out of a flat range
    assert breakouts([103.0, 104.0, 105.0]) == ["breakout_up"]  # once, not three times
    assert breakouts([90.0, 89.0]) == ["breakout_down"]  # the direction changed


def test_nothing_fires_before_there_is_enough_history() -> None:
    assert _feed(PriceStructure(min_history=15), [100.0, 110.0, 120.0]) == []


def test_the_trend_state_fires_on_a_flip_across_the_average_not_on_staying_above() -> None:
    structure = PriceStructure(trend_window=5, breakout_lookback=5, min_history=99)
    rising = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0]
    assert _feed(structure, rising) == []  # the first state is just learned
    assert _feed(structure, [95.0]) == ["trend_state"]  # dropped below the average


def test_a_vwap_extreme_fires_when_the_deviation_crosses_and_again_only_after_it_returns() -> None:
    structure = PriceStructure(vwap_threshold=0.01)

    def push(dev: float) -> list[str]:
        return [s.signal_type for s in structure.update(101.0, 99.0, 100.0, dev)]

    assert push(0.002) == []
    assert push(0.012) == ["vwap_deviation_extreme"]
    assert push(0.015) == []  # still extreme: no repeat
    assert push(0.001) == []  # back to normal
    assert push(-0.011) == ["vwap_deviation_extreme"]  # the other side
