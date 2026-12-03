"""Price jumps that look like an unadjusted corporate action.

A Nifty stock essentially never moves 30 percent in one session on trading alone: such a step in
the daily closes is a split or bonus that the data provider has not (yet) applied to older bars.
Angel One does adjust its history, but not at once (TECHM showed a 47.6 percent step on
30 November 2026 that the broker still served unadjusted three days later). The ratio is not
guessed here; callers say the data is suspect until the provider restates it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

JUMP_THRESHOLD = 0.30
JUMP_LOOKBACK_SESSIONS = 90  # after this the jump's weight in the volatility estimate is gone


@dataclass(frozen=True)
class PriceJump:
    day: date  # the first session on the new price scale
    change: float  # close over previous close, minus one

    def describe(self) -> str:
        return (
            f"price moved {self.change:+.0%} in one session on {self.day}: likely a split or "
            "bonus the data provider has not adjusted yet"
        )


def price_jump_steps(closes: Sequence[float]) -> list[int]:
    """Every index whose close is a jump from the one before it, oldest first."""
    return [
        i
        for i in range(1, len(closes))
        if closes[i - 1] > 0 and abs(closes[i] / closes[i - 1] - 1.0) >= JUMP_THRESHOLD
    ]


def latest_price_jump(
    days: Sequence[date], closes: Sequence[float], lookback: int = JUMP_LOOKBACK_SESSIONS
) -> PriceJump | None:
    """The most recent jump among the last `lookback` session-to-session moves, or None."""
    first = max(1, len(closes) - lookback)
    for i in range(len(closes) - 1, first - 1, -1):
        previous = closes[i - 1]
        if previous > 0 and abs(closes[i] / previous - 1.0) >= JUMP_THRESHOLD:
            return PriceJump(days[i], closes[i] / previous - 1.0)
    return None
