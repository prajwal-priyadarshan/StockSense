"""StockSense clock package: the `Clock` abstraction and its live/replay implementations."""

from stocksense_clock.base import CancelHandle, Clock
from stocksense_clock.calendar import (
    IST,
    load_holidays,
    minute_of_session,
    previous_trading_day,
    price_session_date,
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
    "load_holidays",
    "minute_of_session",
    "previous_trading_day",
    "price_session_date",
    "session_state",
    "sessions_between",
    "trading_session_window",
]
