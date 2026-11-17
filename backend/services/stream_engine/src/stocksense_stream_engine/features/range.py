"""Range expansion and gap-vs-previous-close (PHASE-02 §6.5.3)."""

from __future__ import annotations

from collections import deque


class RollingAverage:
    """A rolling mean of bar ranges over a fixed-size window, feeding `range_expansion`'s
    denominator (same deque-based shape as `RealizedVolatility`)."""

    def __init__(self, window: int) -> None:
        if window < 2:
            raise ValueError("window must be >= 2")
        self._window = window
        self._values: deque[float] = deque(maxlen=window)

    def update(self, value: float) -> float | None:
        """Add a value; returns the current rolling mean, or None until the window fills."""
        self._values.append(value)
        if len(self._values) < self._window:
            return None
        return sum(self._values) / len(self._values)

    def __len__(self) -> int:
        return len(self._values)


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
