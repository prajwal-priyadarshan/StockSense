import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from stocksense_quant import features_at, log_returns

positive_prices = st.lists(st.floats(1.0, 1000.0), min_size=2, max_size=60)


def test_log_returns_hand_value() -> None:
    assert log_returns([100.0, 110.0]) == [pytest.approx(math.log(1.1))]


def test_log_returns_reject_non_positive_prices() -> None:
    with pytest.raises(ValueError):
        log_returns([100.0, 0.0])


def test_no_features_before_enough_history() -> None:
    f = features_at([100.0, 101.0], t=0)
    assert f.log_return_1d is None
    assert f.realized_vol_20d is None
    assert f.ewma_vol is None
    assert f.feature_set_version == "eod_v1"


def test_realized_vol_matches_hand_value_for_alternating_returns() -> None:
    # Alternating +/-0.01 log returns over 21 closes give 20 returns. Sample variance of the
    # last 20 is 20 * 1e-4 / 19.
    closes = [100.0]
    for i in range(20):
        closes.append(closes[-1] * math.exp(0.01 if i % 2 == 0 else -0.01))
    f = features_at(closes, t=20)
    assert f.realized_vol_20d == pytest.approx(math.sqrt(20 * 1e-4 / 19))


def test_ewma_vol_of_constant_returns_is_absolute_return() -> None:
    closes = [100.0 * math.exp(0.02 * i) for i in range(40)]
    assert features_at(closes, t=39).ewma_vol == pytest.approx(0.02)


def test_log_return_windows() -> None:
    closes = [float(i) for i in range(1, 30)]
    f = features_at(closes, t=25)
    assert f.log_return_1d == pytest.approx(math.log(26 / 25))
    assert f.log_return_5d == pytest.approx(math.log(26 / 21))
    assert f.log_return_20d == pytest.approx(math.log(26 / 6))


@settings(max_examples=200)
@given(prices=positive_prices, data=st.data())
def test_features_never_use_future_closes(prices: list[float], data: st.DataObject) -> None:
    """Leakage test: rewriting every close after t must not change features at t."""
    t = data.draw(st.integers(0, len(prices) - 1))
    future = data.draw(
        st.lists(st.floats(1.0, 1000.0), min_size=len(prices) - t - 1, max_size=len(prices) - t - 1)
    )
    mutated = prices[: t + 1] + future
    assert features_at(prices, t) == features_at(mutated, t)
