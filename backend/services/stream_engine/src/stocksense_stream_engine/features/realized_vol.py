"""Rolling realized volatility from a fixed-size window of log returns (PHASE-02 §6.5.3)."""

from __future__ import annotations

import math
from collections import deque


class RealizedVolatility:
    """The sample standard deviation of log returns over a rolling window of size `window`."""

    def __init__(self, window: int) -> None:
        if window < 2:
            raise ValueError("window must be >= 2")
        self._window = window
        self._returns: deque[float] = deque(maxlen=window)

    def update(self, log_return: float) -> float | None:
        """Add a log return; returns the current realized vol, or None until the window fills."""
        self._returns.append(log_return)
        if len(self._returns) < self._window:
            return None
        mean = sum(self._returns) / len(self._returns)
        variance = sum((r - mean) ** 2 for r in self._returns) / (len(self._returns) - 1)
        return math.sqrt(variance)

    def __len__(self) -> int:
        return len(self._returns)
