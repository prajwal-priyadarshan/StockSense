from datetime import UTC, date, datetime

import pytest
from stocksense_clock.calendar import load_holidays, session_state
from stocksense_domain import MarketSessionState

HOLIDAYS = frozenset({date(2026, 11, 8)})


def _ist_naive_utc(y: int, m: int, d: int, h: int, mi: int) -> datetime:
    # IST is UTC+5:30; build the UTC instant that corresponds to the given IST wall-clock time.
    from datetime import timedelta

    ist_dt = datetime(y, m, d, h, mi, tzinfo=UTC) - timedelta(hours=5, minutes=30)
    return ist_dt


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (8, 59, MarketSessionState.CLOSED),
        (9, 0, MarketSessionState.PRE_OPEN),
        (9, 14, MarketSessionState.PRE_OPEN),
        (9, 15, MarketSessionState.NORMAL),
        (12, 0, MarketSessionState.NORMAL),
        (15, 29, MarketSessionState.NORMAL),
        (15, 30, MarketSessionState.CLOSING),
        (15, 39, MarketSessionState.CLOSING),
        (15, 40, MarketSessionState.POST_CLOSE),
        (15, 59, MarketSessionState.POST_CLOSE),
        (16, 0, MarketSessionState.CLOSED),
    ],
)
def test_session_windows_on_a_weekday(hour: int, minute: int, expected: MarketSessionState) -> None:
    # 2026-09-23 is a Wednesday.
    at = _ist_naive_utc(2026, 9, 23, hour, minute)
    assert session_state(at, frozenset()) == expected


def test_weekend_is_closed_even_during_normal_hours() -> None:
    # 2026-09-27 is a Sunday.
    at = _ist_naive_utc(2026, 9, 27, 12, 0)
    assert session_state(at, frozenset()) == MarketSessionState.CLOSED


def test_holiday_is_closed_even_during_normal_hours() -> None:
    at = _ist_naive_utc(2026, 11, 8, 12, 0)
    assert session_state(at, HOLIDAYS) == MarketSessionState.CLOSED


def test_session_state_requires_timezone_aware_input() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        session_state(datetime(2026, 9, 23, 10, 0), frozenset())


def test_load_holidays_includes_verified_entry() -> None:
    holidays = load_holidays()
    assert date(2026, 11, 8) in holidays
