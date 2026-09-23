"""OHLCV bar value type and its invariants (TRD §6.2 `market.bars.*`; PHASE-02 property tests:
high >= max(open, close), low <= min(open, close), volume non-negative).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from stocksense_domain.types import Symbol


@dataclass(frozen=True, slots=True)
class Bar:
    symbol: Symbol
    bar_start: datetime
    bar_end: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: float | None = None
    trades: int | None = None
    is_final: bool = True

    def __post_init__(self) -> None:
        if self.bar_start.tzinfo is None or self.bar_end.tzinfo is None:
            raise ValueError("bar_start/bar_end must be timezone-aware")
        if self.bar_end <= self.bar_start:
            raise ValueError("bar_end must be after bar_start")
        if self.volume < 0:
            raise ValueError("volume must be non-negative")
        if self.high < self.low:
            raise ValueError("high must be >= low")
        if self.high < max(self.open, self.close):
            raise ValueError("high must be >= max(open, close)")
        if self.low > min(self.open, self.close):
            raise ValueError("low must be <= min(open, close)")
        if self.trades is not None and self.trades < 0:
            raise ValueError("trades must be non-negative")
