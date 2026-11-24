"""StockSense clock package: the `Clock` abstraction and its live/replay implementations."""

from stocksense_clock.base import CancelHandle, Clock
from stocksense_clock.calendar import (
    IST,
    calendar_covered_through,
    load_holidays,
    minute_of_session,
    previous_trading_day,
    session_state,
    sessions_between,
    trading_session_window,
)
from stocksense_clock.live import LiveClock
from stocksense_clock.replay import ReplayClock

__version__ = "0.1.0"

__all__ = [
    "IST",
    "CancelHandle",
    "Clock",
    "LiveClock",
    "ReplayClock",
    "calendar_covered_through",
    "load_holidays",
    "minute_of_session",
    "previous_trading_day",
    "session_state",
    "sessions_between",
    "trading_session_window",
]
