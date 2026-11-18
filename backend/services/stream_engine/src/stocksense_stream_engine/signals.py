"""Anomaly signal detection: threshold crossings on streaming features (PHASE-02 §6.5.4). Each
detected crossing maps directly onto a `market.signals` payload's fields.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class SignalCrossing:
    signal_type: str
    value: float
    threshold: float
    window: str
    z_score: float | None = None


def check_volume_z_score(
    z_score: float | None, threshold: float, window: str
) -> SignalCrossing | None:
    if z_score is None or abs(z_score) < threshold:
        return None
    return SignalCrossing(
        signal_type="volume_z_score",
        value=z_score,
        threshold=threshold,
        window=window,
        z_score=z_score,
    )


def check_range_expansion(expansion: float, threshold: float, window: str) -> SignalCrossing | None:
    if expansion < threshold:
        return None
    return SignalCrossing(
        signal_type="range_expansion", value=expansion, threshold=threshold, window=window
    )


class PriceStructure:
    """The price-structure signals (REMAINING-WORK C-23): breakouts, trend state and VWAP-deviation
    extremes, from finished one-minute bars.

    Each fires on a change, not on every bar it holds: a breakout is a new direction, the trend
    state a flip of the close across its average, and a VWAP extreme the moment the deviation
    crosses its threshold. A signal that repeated every minute would swamp the evidence it feeds.
    """

    def __init__(
        self,
        *,
        breakout_lookback: int = 30,
        min_history: int = 15,
        trend_window: int = 20,
        vwap_threshold: float = 0.01,
        window: str = "1m",
    ) -> None:
        self._highs: deque[float] = deque(maxlen=breakout_lookback)
        self._lows: deque[float] = deque(maxlen=breakout_lookback)
        self._closes: deque[float] = deque(maxlen=trend_window)
        self._min_history = min_history
        self._trend_window = trend_window
        self._vwap_threshold = vwap_threshold
        self._window = window
        self._breakout: str | None = None
        self._trend: int | None = None
        self._vwap_side: int = 0

    def update(
        self, high: float, low: float, close: float, vwap_deviation: float | None
    ) -> list[SignalCrossing]:
        out: list[SignalCrossing] = []

        if len(self._highs) >= self._min_history:
            level_high, level_low = max(self._highs), min(self._lows)
            direction = "up" if close > level_high else "down" if close < level_low else None
            if direction is not None and direction != self._breakout:
                level = level_high if direction == "up" else level_low
                out.append(SignalCrossing(f"breakout_{direction}", close, level, self._window))
            if direction is not None:
                self._breakout = direction
        self._highs.append(high)
        self._lows.append(low)

        self._closes.append(close)
        if len(self._closes) == self._trend_window:
            average = sum(self._closes) / len(self._closes)
            state = 1 if close > average else -1 if close < average else (self._trend or 0)
            if self._trend is not None and state != self._trend and state != 0:
                out.append(SignalCrossing("trend_state", float(state), average, self._window))
            if state != 0:
                self._trend = state

        if vwap_deviation is not None:
            side = (
                1 if vwap_deviation >= self._vwap_threshold
                else -1 if vwap_deviation <= -self._vwap_threshold
                else 0
            )  # fmt: skip
            if side != 0 and side != self._vwap_side:
                out.append(
                    SignalCrossing(
                        "vwap_deviation_extreme",
                        vwap_deviation,
                        self._vwap_threshold * side,
                        self._window,
                    )
                )
            self._vwap_side = side
        return out
