"""Range expansion and gap-vs-previous-close (PHASE-02 §6.5.3)."""

from __future__ import annotations


def range_expansion(current_range: float, average_range: float) -> float:
    """Ratio of the current bar's (high - low) range to a rolling average range; > 1 means
    expansion."""
    if average_range <= 0:
        raise ValueError("average_range must be positive")
    if current_range < 0:
        raise ValueError("current_range must be non-negative")
    return current_range / average_range


def gap_vs_previous_close(open_price: float, previous_close: float) -> float:
    """Fractional gap between today's open and the prior session's close."""
    if previous_close <= 0:
        raise ValueError("previous_close must be positive")
    return (open_price - previous_close) / previous_close
