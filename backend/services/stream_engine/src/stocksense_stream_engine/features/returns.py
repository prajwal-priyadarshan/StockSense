"""Log return between consecutive bar closes (PHASE-02 §6.5.3)."""

from __future__ import annotations

import math


def log_return(current_close: float, previous_close: float) -> float:
    if current_close <= 0 or previous_close <= 0:
        raise ValueError("prices must be positive")
    return math.log(current_close / previous_close)
