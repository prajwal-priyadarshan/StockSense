import asyncio
from datetime import UTC, datetime, timedelta

from stocksense_clock import LiveClock


def test_now_is_utc_aware_and_close_to_wall_clock() -> None:
    clock = LiveClock(holidays=frozenset())
    before = datetime.now(UTC)
    reported = clock.now()
    after = datetime.now(UTC)
    assert before <= reported <= after
    assert reported.tzinfo is not None


def test_sleep_until_past_time_returns_immediately() -> None:
    async def run() -> None:
        clock = LiveClock(holidays=frozenset())
        await asyncio.wait_for(clock.sleep_until(clock.now() - timedelta(seconds=1)), timeout=1)

    asyncio.run(run())


def test_schedule_fires_and_can_be_cancelled() -> None:
    async def run() -> None:
        clock = LiveClock(holidays=frozenset())
        fired = []
        cancel = clock.schedule(clock.now() + timedelta(seconds=0.05), lambda: fired.append(1))
        await asyncio.sleep(0.1)
        assert fired == [1]

        fired.clear()
        cancel2 = clock.schedule(clock.now() + timedelta(seconds=0.05), lambda: fired.append(1))
        cancel2()
        await asyncio.sleep(0.1)
        assert fired == []
        cancel()  # cancelling an already-fired handle must not raise

    asyncio.run(run())
