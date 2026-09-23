"""Gap detection: no tick for an actively-traded instrument for longer than a threshold during
the session (PHASE-02 §6.4.4). Driven entirely by explicit timestamps — never the system clock —
so this is deterministic under replay too.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Gap:
    instrument_token: int
    last_tick_at: datetime
    detected_at: datetime
    gap_seconds: float


class GapDetector:
    def __init__(self, threshold: timedelta) -> None:
        self._threshold = threshold
        self._last_tick_at: dict[int, datetime] = {}
        self._reported: set[int] = set()

    def record_tick(self, instrument_token: int, at: datetime) -> None:
        self._last_tick_at[instrument_token] = at
        self._reported.discard(instrument_token)  # a fresh tick clears any open gap report

    def check(self, instrument_token: int, now: datetime) -> Gap | None:
        """Call periodically (driven by `Clock`) for each actively-subscribed instrument."""
        last = self._last_tick_at.get(instrument_token)
        if last is None or instrument_token in self._reported:
            return None
        elapsed = now - last
        if elapsed < self._threshold:
            return None
        self._reported.add(instrument_token)
        return Gap(
            instrument_token=instrument_token,
            last_tick_at=last,
            detected_at=now,
            gap_seconds=elapsed.total_seconds(),
        )
