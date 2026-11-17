"""A tick feed that heals itself.

The broker SDKs retry a lost WebSocket a few times and then give up for good ("max retry attempts
reached"). Angel's login token also lapses overnight, so a feed started yesterday cannot reconnect
today. Either way the process stayed up with a dead feed and nothing restarted it. This wrapper
watches the inner feed and, while the market is (about to be) open, logs in again, builds a fresh
feed, resubscribes everything and carries on, backing off between failed attempts.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from stocksense_clock import Clock
from stocksense_domain import MarketSessionState
from stocksense_market_data import TickFeed
from stocksense_observability import get_logger

logger = get_logger(__name__)

_ACTIVE = frozenset(
    {MarketSessionState.PRE_OPEN, MarketSessionState.NORMAL, MarketSessionState.CLOSING}
)
SILENT_AFTER = timedelta(seconds=30)  # in session, no ticks for this long means a dead socket
MIN_BACKOFF = timedelta(seconds=15)
MAX_BACKOFF = timedelta(minutes=5)

FeedFactory = Callable[[], Awaitable[TickFeed | None]]


class ResilientFeed:
    def __init__(self, first: TickFeed, factory: FeedFactory, clock: Clock) -> None:
        self._inner: TickFeed | None = first
        self._factory = factory
        self._clock = clock
        self._desired: set[int] = set()
        self._queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue()
        self._pump_task: asyncio.Task[None] | None = None
        self._supervisor: asyncio.Task[None] | None = None
        self._last_tick_at: datetime | None = None
        self._started_at: datetime | None = None
        self._next_attempt_at: datetime | None = None
        self._backoff = MIN_BACKOFF
        self.restarts = 0

    # --- TickFeed ---
    @property
    def status(self) -> str:
        return self._inner.status if self._inner is not None else "down"

    def start(self) -> None:
        assert self._inner is not None
        self._inner.start()
        self._started_at = self._clock.now()
        self._pump_task = asyncio.create_task(self._pump(self._inner))
        self._supervisor = asyncio.create_task(self._supervise())

    def stop(self) -> None:
        for task in (self._supervisor, self._pump_task):
            if task is not None:
                task.cancel()
        if self._inner is not None:
            self._inner.stop()

    def subscribe(self, instrument_tokens: list[int]) -> None:
        self._desired |= set(instrument_tokens)
        if self._inner is not None:
            self._inner.subscribe(instrument_tokens)

    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        self._desired -= set(instrument_tokens)
        if self._inner is not None:
            self._inner.unsubscribe(instrument_tokens)

    async def ticks(self) -> AsyncIterator[list[dict[str, Any]]]:
        while True:
            yield await self._queue.get()

    # --- supervision ---
    async def _pump(self, inner: TickFeed) -> None:
        async for batch in inner.ticks():
            self._last_tick_at = self._clock.now()
            self._queue.put_nowait(batch)

    def unhealthy(self, now: datetime) -> bool:
        if self._inner is None or self._inner.status == "down":
            return True
        if not self._desired or self._clock.market_session(now) is not MarketSessionState.NORMAL:
            return False
        reference = self._last_tick_at or self._started_at
        return reference is None or now - reference > SILENT_AFTER

    async def check(self) -> bool:
        """One supervision step. True if the feed was replaced."""
        now = self._clock.now()
        if self._clock.market_session(now) not in _ACTIVE or not self.unhealthy(now):
            self._backoff = MIN_BACKOFF if self.status == "connected" else self._backoff
            return False
        if self._next_attempt_at is not None and now < self._next_attempt_at:
            return False
        self._next_attempt_at = now + self._backoff
        self._backoff = min(self._backoff * 2, MAX_BACKOFF)
        logger.warning("feed_restarting", extra={"status": self.status, "restarts": self.restarts})
        try:
            fresh = await self._factory()
        except Exception:  # noqa: BLE001 - a failed attempt is retried after the back-off
            logger.exception("feed_restart_failed")
            return False
        if fresh is None:
            logger.error("feed_restart_login_rejected")
            return False
        old, old_pump = self._inner, self._pump_task
        self._inner = fresh
        fresh.start()
        if self._desired:
            fresh.subscribe(sorted(self._desired))
        self._started_at = now
        self._last_tick_at = None
        self._pump_task = asyncio.create_task(self._pump(fresh))
        if old_pump is not None:
            old_pump.cancel()
        if old is not None:
            with contextlib.suppress(Exception):
                old.stop()
        self.restarts += 1
        self._backoff = MIN_BACKOFF
        logger.info("feed_restarted", extra={"restarts": self.restarts})
        return True

    async def _supervise(self) -> None:
        while True:
            await asyncio.sleep(10)
            try:
                await self.check()
            except Exception:  # noqa: BLE001 - supervision must outlive any single failure
                logger.exception("feed_supervision_error")
