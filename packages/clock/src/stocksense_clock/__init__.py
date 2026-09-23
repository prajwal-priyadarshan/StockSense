"""StockSense clock package: the `Clock` abstraction and its live/replay implementations."""

from stocksense_clock.base import CancelHandle, Clock
from stocksense_clock.calendar import load_holidays, session_state
from stocksense_clock.live import LiveClock
from stocksense_clock.replay import ReplayClock

__version__ = "0.1.0"

__all__ = [
    "CancelHandle",
    "Clock",
    "LiveClock",
    "ReplayClock",
    "load_holidays",
    "session_state",
]
