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
