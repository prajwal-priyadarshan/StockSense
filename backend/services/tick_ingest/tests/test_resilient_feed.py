import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from stocksense_domain import MarketSessionState
from stocksense_tick_ingest.resilient_feed import ResilientFeed

OPEN = datetime(2026, 11, 17, 5, 0, tzinfo=UTC)  # 10:30 IST, a Tuesday


class Clock:
    def __init__(
        self, now: datetime = OPEN, session: MarketSessionState = MarketSessionState.NORMAL
    ):
        self.t = now
        self.session = session

    def now(self) -> datetime:
        return self.t

    def market_session(self, now: datetime | None = None) -> MarketSessionState:
        return self.session


class Feed:
    def __init__(self, status: str = "connected") -> None:
        self._status = status
        self.started = self.stopped = False
        self.subscribed: list[int] = []
        self.queue: asyncio.Queue[list[dict[str, Any]]] = asyncio.Queue()

    @property
    def status(self) -> str:
        return self._status

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def subscribe(self, tokens: list[int]) -> None:
        self.subscribed += tokens

    def unsubscribe(self, tokens: list[int]) -> None:
        pass

    async def ticks(self):  # type: ignore[no-untyped-def]
        while True:
            yield await self.queue.get()


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_a_dead_feed_is_replaced_and_resubscribed() -> None:
    async def go() -> None:
        clock = Clock()
        old, new = Feed("down"), Feed()

        async def factory() -> Feed:
            return new

        feed = ResilientFeed(old, factory, clock)  # type: ignore[arg-type]
        feed.start()
        feed.subscribe([1, 2, 3])
        assert await feed.check() is True
        assert old.stopped and new.started
        assert sorted(new.subscribed) == [1, 2, 3]
        new.queue.put_nowait([{"x": 1}])
        batch = await asyncio.wait_for(feed.ticks().__anext__(), 1)
        assert batch == [{"x": 1}]
        feed.stop()

    _run(go())


def test_a_silent_connected_socket_is_replaced_in_session_only() -> None:
    async def go() -> None:
        clock = Clock()
        calls: list[int] = []

        async def factory() -> Feed:
            calls.append(1)
            return Feed()

        feed = ResilientFeed(Feed(), factory, clock)  # type: ignore[arg-type]
        feed.start()
        feed.subscribe([1])
        assert await feed.check() is False  # just started: not silent yet
        clock.t += timedelta(seconds=45)
        assert await feed.check() is True  # connected but no tick for 45 s
        clock.t += timedelta(minutes=10)
        clock.session = MarketSessionState.CLOSED
        assert await feed.check() is False  # after hours, silence is normal
        assert len(calls) == 1
        feed.stop()

    _run(go())


def test_failed_logins_back_off_instead_of_hammering_the_broker() -> None:
    async def go() -> None:
        clock = Clock()
        calls: list[int] = []

        async def factory() -> None:
            calls.append(1)
            return None  # login rejected

        feed = ResilientFeed(Feed("down"), factory, clock)  # type: ignore[arg-type]
        feed.start()
        await feed.check()
        await feed.check()  # same instant: still inside the back-off
        assert len(calls) == 1
        clock.t += timedelta(seconds=16)
        await feed.check()
        assert len(calls) == 2
        clock.t += timedelta(seconds=20)  # the back-off doubled to 30 s
        await feed.check()
        assert len(calls) == 2
        feed.stop()

    _run(go())


def test_nothing_restarts_outside_the_trading_session() -> None:
    async def go() -> None:
        clock = Clock(session=MarketSessionState.CLOSED)
        calls: list[int] = []

        async def factory() -> Feed:
            calls.append(1)
            return Feed()

        feed = ResilientFeed(Feed("down"), factory, clock)  # type: ignore[arg-type]
        feed.start()
        assert await feed.check() is False
        assert calls == []
        feed.stop()

    _run(go())
