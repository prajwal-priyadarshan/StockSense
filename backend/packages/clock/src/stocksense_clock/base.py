"""The Clock abstraction (ARCHITECTURE §3.4, PHASE-01 §6.4).

No service is permitted to read the system clock directly (`datetime.now()`, `time.time()`);
every timer, decay calculation and "as of" query goes through an injected `Clock` instead, so a
`ReplayClock` can drive the exact same code deterministically during backtests.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime

from stocksense_domain import MarketSessionState

#: Returned by `schedule()`; calling it cancels the pending callback (a no-op if it already fired).
CancelHandle = Callable[[], None]


class Clock(ABC):
    """Source of truth for time, used by every service instead of the system clock."""

    @abstractmethod
    def now(self) -> datetime:
        """The current time, timezone-aware in UTC."""

    @abstractmethod
    async def sleep_until(self, when: datetime) -> None:
        """Suspend the calling coroutine until the clock reaches `when`."""

    @abstractmethod
    def schedule(self, when: datetime, callback: Callable[[], None]) -> CancelHandle:
        """Register `callback` to run once the clock reaches `when`; returns a canceller."""

    @abstractmethod
    def market_session(self, now: datetime | None = None) -> MarketSessionState:
        """The NSE equity session state at `now` (defaults to `self.now()`)."""
