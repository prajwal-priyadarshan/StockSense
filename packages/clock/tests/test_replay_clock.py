import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from stocksense_clock import ReplayClock

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)  # ~09:30 IST, a weekday normal session


def test_now_only_changes_on_advance() -> None:
    clock = ReplayClock(START, holidays=frozenset())
    assert clock.now() == START
    clock.advance_to(START + timedelta(seconds=5))
    assert clock.now() == START + timedelta(seconds=5)


def test_advance_backwards_raises() -> None:
    clock = ReplayClock(START, holidays=frozenset())
    clock.advance_to(START + timedelta(seconds=5))
    with pytest.raises(ValueError, match="backwards"):
        clock.advance_to(START)


def test_sleep_until_resumes_when_harness_advances_past_deadline() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        deadline = START + timedelta(seconds=10)
        task = asyncio.create_task(clock.sleep_until(deadline))
        await asyncio.sleep(0)  # let the task register its waiter
        assert not task.done()

        clock.advance_to(START + timedelta(seconds=5))
        await asyncio.sleep(0)
        assert not task.done()

        clock.advance_to(deadline)
        await asyncio.wait_for(task, timeout=1)
        assert task.done()

    asyncio.run(run())


def test_schedule_fires_in_deadline_order_on_advance() -> None:
    clock = ReplayClock(START, holidays=frozenset())
    fired: list[str] = []
    clock.schedule(START + timedelta(seconds=10), lambda: fired.append("second"))
    clock.schedule(START + timedelta(seconds=5), lambda: fired.append("first"))

    clock.advance_to(START + timedelta(seconds=20))
    assert fired == ["first", "second"]


def test_schedule_cancel_prevents_callback() -> None:
    clock = ReplayClock(START, holidays=frozenset())
    fired: list[str] = []
    cancel = clock.schedule(START + timedelta(seconds=5), lambda: fired.append("x"))
    cancel()
    clock.advance_to(START + timedelta(seconds=10))
    assert fired == []


def test_schedule_in_the_past_fires_immediately() -> None:
    clock = ReplayClock(START, holidays=frozenset())
    fired: list[str] = []
    clock.schedule(START - timedelta(seconds=1), lambda: fired.append("x"))
    assert fired == ["x"]
