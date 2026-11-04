"""Point-in-time EOD features (PHASE-03 §6.1, feature set `eod_v1`).

Every function takes the full closes series but only reads up to the issue index `t`. The
leakage test in `tests/test_features.py` checks that altering any close after `t` leaves the
features at `t` unchanged.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

FEATURE_SET_VERSION = "eod_v1"
REALIZED_VOL_WINDOW = 20
EWMA_LAMBDA = 0.94


@dataclass(frozen=True)
class EodFeatures:
    """Features known at the close of session `t`. `None` means not enough history yet."""

    feature_set_version: str
    log_return_1d: float | None
    log_return_5d: float | None
    log_return_20d: float | None
    realized_vol_20d: float | None
    ewma_vol: float | None


def log_returns(closes: Sequence[float]) -> list[float]:
    """Consecutive log returns. Length is len(closes) - 1."""
    for c in closes:
        if c <= 0.0:
            raise ValueError("closes must be strictly positive")
    return [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]


def features_at(closes: Sequence[float], t: int) -> EodFeatures:
    """Features at index `t`, computed from `closes[: t + 1]` only."""
    if not 0 <= t < len(closes):
        raise IndexError(f"index {t} is outside the closes series")
    visible = closes[: t + 1]
    rets = log_returns(visible)

    return EodFeatures(
        feature_set_version=FEATURE_SET_VERSION,
        log_return_1d=_log_return_over(visible, 1),
        log_return_5d=_log_return_over(visible, 5),
        log_return_20d=_log_return_over(visible, 20),
        realized_vol_20d=_realized_vol(rets, REALIZED_VOL_WINDOW),
        ewma_vol=_ewma_vol(rets, EWMA_LAMBDA),
    )


def _log_return_over(visible: Sequence[float], window: int) -> float | None:
    if len(visible) <= window:
        return None
    return math.log(visible[-1] / visible[-1 - window])


def _realized_vol(rets: Sequence[float], window: int) -> float | None:
    """Sample standard deviation of the last `window` log returns."""
    if len(rets) < window or window < 2:
        return None
    tail = rets[-window:]
    mean = sum(tail) / window
    variance = sum((r - mean) ** 2 for r in tail) / (window - 1)
    return math.sqrt(variance)


def _ewma_vol(rets: Sequence[float], lam: float) -> float | None:
    """Square root of the EWMA variance over all returns visible so far."""
    if len(rets) < 2:
        return None
    seed_len = min(REALIZED_VOL_WINDOW, len(rets))
    variance = sum(r * r for r in rets[:seed_len]) / seed_len
    for r in rets[seed_len:]:
        variance = lam * variance + (1.0 - lam) * r * r
    return math.sqrt(variance)
