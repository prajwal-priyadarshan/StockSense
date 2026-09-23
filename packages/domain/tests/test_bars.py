from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from stocksense_domain import Bar, Symbol

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def _bar(**overrides: object) -> Bar:
    defaults: dict[str, object] = {
        "symbol": Symbol("INFY"),
        "bar_start": START,
        "bar_end": START + timedelta(minutes=1),
        "open": 100.0,
        "high": 101.0,
        "low": 99.0,
        "close": 100.5,
        "volume": 1000,
    }
    defaults.update(overrides)
    return Bar(**defaults)  # type: ignore[arg-type]


def test_valid_bar_constructs() -> None:
    bar = _bar()
    assert bar.symbol.value == "INFY"


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        _bar(bar_start=datetime(2026, 9, 23, 4, 0))  # noqa: DTZ001


def test_bar_end_must_be_after_bar_start() -> None:
    with pytest.raises(ValueError, match="bar_end must be after"):
        _bar(bar_end=START)


def test_negative_volume_rejected() -> None:
    with pytest.raises(ValueError, match="volume must be non-negative"):
        _bar(volume=-1)


def test_high_below_close_rejected() -> None:
    with pytest.raises(ValueError, match="high must be >= max"):
        _bar(high=100.0, close=100.5)


def test_low_above_open_rejected() -> None:
    with pytest.raises(ValueError, match="low must be <= min"):
        _bar(low=100.2, open=100.0, close=100.5)


def test_negative_trades_rejected() -> None:
    with pytest.raises(ValueError, match="trades must be non-negative"):
        _bar(trades=-1)


@given(
    open_=st.floats(min_value=1, max_value=100000, allow_nan=False, allow_infinity=False),
    close=st.floats(min_value=1, max_value=100000, allow_nan=False, allow_infinity=False),
    spread=st.floats(min_value=0, max_value=1000, allow_nan=False, allow_infinity=False),
    volume=st.integers(min_value=0, max_value=10_000_000),
)
def test_bar_invariants_hold_for_any_valid_construction(
    open_: float, close: float, spread: float, volume: int
) -> None:
    """Property: for any open/close, a high >= max(open,close) and low <= min(open,close) - spread
    always constructs; the invariants are exactly the check `__post_init__` enforces."""
    high = max(open_, close) + spread
    low = min(open_, close) - spread
    bar = _bar(open=open_, high=high, low=low, close=close, volume=volume)
    assert bar.high >= max(bar.open, bar.close)
    assert bar.low <= min(bar.open, bar.close)
    assert bar.volume >= 0
