"""Trading-calendar-aware horizon maturity (PHASE-03 §6.7, risks table).

Maturity is `n` trading days after the issue date: weekends and NSE holidays are skipped. The
holiday set comes from the same source the Clock uses (`stocksense_clock.calendar.load_holidays`).
"""

from __future__ import annotations

from datetime import date, timedelta


def is_trading_day(d: date, holidays: frozenset[date]) -> bool:
    return d.weekday() < 5 and d not in holidays


def add_trading_days(d: date, n: int, holidays: frozenset[date]) -> date:
    """The date `n` trading days after `d`. `d` itself is not counted."""
    if n < 0:
        raise ValueError("n must be non-negative")
    current = d
    remaining = n
    while remaining > 0:
        current += timedelta(days=1)
        if is_trading_day(current, holidays):
            remaining -= 1
    return current
