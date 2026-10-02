import math

import pytest
from stocksense_stream_engine.features.range import (
    RollingAverage,
    gap_vs_previous_close,
    range_expansion,
)
from stocksense_stream_engine.features.realized_vol import RealizedVolatility
from stocksense_stream_engine.features.returns import log_return
from stocksense_stream_engine.features.volume_profile import TimeOfDayStats, VolumeProfile
from stocksense_stream_engine.features.vwap import vwap_deviation


def test_log_return_matches_reference() -> None:
    assert log_return(110.0, 100.0) == pytest.approx(math.log(1.1))
    assert log_return(100.0, 100.0) == 0.0


def test_log_return_rejects_non_positive_prices() -> None:
    with pytest.raises(ValueError, match="positive"):
        log_return(0.0, 100.0)
    with pytest.raises(ValueError, match="positive"):
        log_return(100.0, -1.0)


def test_realized_vol_none_until_window_fills() -> None:
    vol = RealizedVolatility(window=3)
    assert vol.update(0.01) is None
    assert vol.update(0.02) is None
    assert vol.update(-0.01) is not None


def test_realized_vol_matches_sample_stddev_reference() -> None:
    vol = RealizedVolatility(window=3)
    returns = [0.01, -0.02, 0.03]
    result = None
    for r in returns:
        result = vol.update(r)
    mean = sum(returns) / 3
    expected = math.sqrt(sum((r - mean) ** 2 for r in returns) / 2)
    assert result == pytest.approx(expected)


def test_realized_vol_window_slides() -> None:
    vol = RealizedVolatility(window=2)
    vol.update(0.01)
    first = vol.update(0.02)
    # Adding a third value should drop the first (window=2), changing the result.
    second = vol.update(0.10)
    assert first != second
    assert len(vol) == 2


def test_realized_vol_rejects_too_small_window() -> None:
    with pytest.raises(ValueError, match="window must be >= 2"):
        RealizedVolatility(window=1)


def test_vwap_deviation() -> None:
    assert vwap_deviation(110.0, 100.0) == pytest.approx(0.10)
    assert vwap_deviation(90.0, 100.0) == pytest.approx(-0.10)


def test_vwap_deviation_rejects_non_positive_vwap() -> None:
    with pytest.raises(ValueError, match="positive"):
        vwap_deviation(100.0, 0.0)


def test_range_expansion() -> None:
    assert range_expansion(current_range=2.0, average_range=1.0) == 2.0


def test_range_expansion_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError, match="positive"):
        range_expansion(current_range=1.0, average_range=0.0)
    with pytest.raises(ValueError, match="non-negative"):
        range_expansion(current_range=-1.0, average_range=1.0)


def test_rolling_average_none_until_window_fills() -> None:
    avg = RollingAverage(window=3)
    assert avg.update(1.0) is None
    assert avg.update(2.0) is None
    assert avg.update(3.0) == pytest.approx(2.0)


def test_rolling_average_window_slides() -> None:
    avg = RollingAverage(window=2)
    avg.update(1.0)
    first = avg.update(3.0)
    second = avg.update(5.0)
    assert first == pytest.approx(2.0)
    assert second == pytest.approx(4.0)
    assert len(avg) == 2


def test_rolling_average_rejects_too_small_window() -> None:
    with pytest.raises(ValueError, match="window must be >= 2"):
        RollingAverage(window=1)


def test_gap_vs_previous_close() -> None:
    assert gap_vs_previous_close(open_price=105.0, previous_close=100.0) == pytest.approx(0.05)


def test_gap_vs_previous_close_rejects_non_positive_previous_close() -> None:
    with pytest.raises(ValueError, match="positive"):
        gap_vs_previous_close(open_price=100.0, previous_close=0.0)


def test_volume_profile_z_score() -> None:
    profile = VolumeProfile({0: TimeOfDayStats(mean=1000.0, stddev=100.0)})
    assert profile.z_score(0, 1200.0) == pytest.approx(2.0)


def test_volume_profile_none_when_no_history_or_zero_stddev() -> None:
    profile = VolumeProfile({0: TimeOfDayStats(mean=1000.0, stddev=0.0)})
    assert profile.z_score(0, 1200.0) is None
    assert profile.z_score(999, 1200.0) is None


def test_volume_profile_from_history() -> None:
    profile = VolumeProfile.from_history({0: [900.0, 1000.0, 1100.0]})
    z = profile.z_score(0, 1000.0)
    assert z == pytest.approx(0.0)


def test_volume_profile_from_history_single_observation_has_zero_stddev() -> None:
    profile = VolumeProfile.from_history({0: [1000.0]})
    assert profile.z_score(0, 2000.0) is None  # stddev == 0 -> undefined z-score
