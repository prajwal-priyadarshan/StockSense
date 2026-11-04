"""`LiveClock` — wall time, used in production (local/paper/live environments)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, date, datetime

from stocksense_domain import MarketSessionState

from stocksense_clock.base import CancelHandle, Clock
from stocksense_clock.calendar import load_holidays, session_state


class LiveClock(Clock):
    """Reads system wall time, converted to UTC internally and IST for session logic."""

    def __init__(self, holidays: frozenset[date] | None = None) -> None:
        self._holidays = holidays if holidays is not None else load_holidays()

    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep_until(self, when: datetime) -> None:
        delay = (when - self.now()).total_seconds()
        if delay > 0:
            await asyncio.sleep(delay)

    def schedule(self, when: datetime, callback: Callable[[], None]) -> CancelHandle:
        loop = asyncio.get_event_loop()
        delay = max(0.0, (when - self.now()).total_seconds())
        handle = loop.call_later(delay, callback)
        return handle.cancel

    def market_session(self, now: datetime | None = None) -> MarketSessionState:
        at = now if now is not None else self.now()
        return session_state(at, self._holidays)
