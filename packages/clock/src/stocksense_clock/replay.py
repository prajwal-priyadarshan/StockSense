"""`ReplayClock` — time advanced explicitly by the replay harness (`replay/player.py`).

Consumers call the same `Clock` API (`now`, `sleep_until`, `schedule`, `market_session`) as under
`LiveClock`; the harness alone decides when simulated time moves, by calling `advance_to()`. This
is what lets replay run faster than real time and makes replay = backtest (ARCHITECTURE §2, P3).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime

from stocksense_domain import MarketSessionState

from stocksense_clock.base import CancelHandle, Clock
from stocksense_clock.calendar import load_holidays, session_state


@dataclass(order=True)
class _Waiter:
    deadline: datetime
    event: asyncio.Event = field(compare=False)


@dataclass(order=True)
class _Scheduled:
    deadline: datetime
    callback: Callable[[], None] = field(compare=False)
    cancelled: bool = field(default=False, compare=False)


class ReplayClock(Clock):
    """A clock whose `now()` only changes when the harness explicitly advances it."""

    def __init__(self, start: datetime, holidays: frozenset[date] | None = None) -> None:
        if start.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        self._current = start
        self._holidays = holidays if holidays is not None else load_holidays()
        self._waiters: list[_Waiter] = []
        self._scheduled: list[_Scheduled] = []

    def now(self) -> datetime:
        return self._current

    def advance_to(self, when: datetime) -> None:
        """Move simulated time forward to `when`, firing any due waiters/callbacks in order."""
        if when < self._current:
            raise ValueError("ReplayClock cannot move backwards")
        self._current = when

        due_waiters = [w for w in self._waiters if w.deadline <= self._current]
        self._waiters = [w for w in self._waiters if w.deadline > self._current]
        for waiter in sorted(due_waiters):
            waiter.event.set()

        due_callbacks = [c for c in self._scheduled if c.deadline <= self._current]
        self._scheduled = [c for c in self._scheduled if c.deadline > self._current]
        for scheduled in sorted(due_callbacks):
            if not scheduled.cancelled:
                scheduled.callback()

    async def sleep_until(self, when: datetime) -> None:
        if when <= self._current:
            return
        waiter = _Waiter(deadline=when, event=asyncio.Event())
        self._waiters.append(waiter)
        await waiter.event.wait()

    def schedule(self, when: datetime, callback: Callable[[], None]) -> CancelHandle:
        if when <= self._current:
            callback()
            return lambda: None
        scheduled = _Scheduled(deadline=when, callback=callback)
        self._scheduled.append(scheduled)

        def cancel() -> None:
            scheduled.cancelled = True

        return cancel

    def market_session(self, now: datetime | None = None) -> MarketSessionState:
        at = now if now is not None else self._current
        return session_state(at, self._holidays)
