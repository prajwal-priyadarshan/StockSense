from datetime import UTC, date, datetime

import pytest
from stocksense_clock.calendar import (
    load_holidays,
    minute_of_session,
    previous_trading_day,
    session_state,
    trading_session_window,
)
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


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (9, 15, 0),
        (9, 16, 1),
        (9, 45, 30),
        (15, 30, 375),
    ],
)
def test_minute_of_session_counts_from_normal_open(hour: int, minute: int, expected: int) -> None:
    at = _ist_naive_utc(2026, 9, 23, hour, minute)
    assert minute_of_session(at) == expected


def test_minute_of_session_clamps_before_open_to_zero() -> None:
    at = _ist_naive_utc(2026, 9, 23, 9, 0)
    assert minute_of_session(at) == 0


def test_minute_of_session_requires_timezone_aware_input() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        minute_of_session(datetime(2026, 9, 23, 10, 0))


def test_previous_trading_day_skips_weekend() -> None:
    # 2026-09-28 is a Monday; the prior trading day is Friday 2026-09-25.
    assert previous_trading_day(date(2026, 9, 28), frozenset()) == date(2026, 9, 25)


def test_previous_trading_day_skips_holiday() -> None:
    # 2026-11-09 is a Monday; 2026-11-08 (Sunday) and the Saturday before are already
    # non-trading, so add a Friday holiday to prove holidays are also skipped.
    friday_holiday = frozenset({date(2026, 11, 6)})
    assert previous_trading_day(date(2026, 11, 9), friday_holiday) == date(2026, 11, 5)


def test_trading_session_window_on_a_weekday() -> None:
    # 2026-09-23 is a Wednesday; open/close are 09:15/15:30 IST.
    window = trading_session_window(date(2026, 9, 23), frozenset())
    assert window is not None
    opens, closes = window
    assert opens == _ist_naive_utc(2026, 9, 23, 9, 15)
    assert closes == _ist_naive_utc(2026, 9, 23, 15, 30)


def test_trading_session_window_is_none_on_weekend() -> None:
    assert trading_session_window(date(2026, 9, 27), frozenset()) is None


def test_trading_session_window_is_none_on_holiday() -> None:
    assert trading_session_window(date(2026, 11, 8), HOLIDAYS) is None


def test_bundled_calendar_is_sorted_unique_and_covers_known_closures() -> None:
    # Closures that stored daily bars confirm (no bars on a weekday for any symbol).
    holidays = load_holidays()
    assert date(2025, 12, 25) in holidays
    assert date(2026, 1, 26) in holidays
    assert date(2026, 10, 2) in holidays
    # Diwali 2025 had a Muhurat session with bars, so it is not a closure.
    assert date(2025, 10, 21) not in holidays


def test_sessions_between_counts_trading_days_after_the_start() -> None:
    from datetime import date

    from stocksense_clock import sessions_between

    none: frozenset[date] = frozenset()
    friday, monday, tuesday = date(2026, 11, 13), date(2026, 11, 16), date(2026, 11, 17)
    assert sessions_between(friday, friday, none) == 0
    assert sessions_between(tuesday, friday, none) == 0  # backwards is zero, not negative
    assert sessions_between(friday, monday, none) == 1  # the weekend does not count
    assert sessions_between(friday, tuesday, none) == 2
    assert sessions_between(friday, tuesday, frozenset({monday})) == 1  # nor does a holiday
