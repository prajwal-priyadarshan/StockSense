"""Every step of the daily run leaves a record: what ran, how it ended, and what it counted."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from itertools import count

import pytest
from stocksense_data_access.pipeline_runs_repo import PipelineRun, StepRecorder

DAY = date(2026, 12, 4)
START = datetime(2026, 12, 4, 10, 30, tzinfo=UTC)


class _Store:
    def __init__(self, broken: bool = False) -> None:
        self.runs: list[PipelineRun] = []
        self.broken = broken

    async def record(self, run: PipelineRun) -> None:
        if self.broken:
            raise ConnectionError("database gone")
        self.runs.append(run)


def _clock():  # type: ignore[no-untyped-def]
    ticks = count()
    return lambda: START + timedelta(seconds=next(ticks))


def test_a_step_that_finishes_is_recorded_ok_with_its_counts_and_duration() -> None:
    store = _Store()

    async def go() -> None:
        async with StepRecorder(store, DAY, _clock()).step("forecasts") as step:
            step.counts["issued"] = 150

    asyncio.run(go())
    (run,) = store.runs
    assert (run.run_date, run.step, run.status) == (DAY, "forecasts", "ok")
    assert run.counts == {"issued": 150}
    assert run.finished_at - run.started_at == timedelta(seconds=1)


def test_a_step_that_raises_is_recorded_failed_and_the_error_still_propagates() -> None:
    store = _Store()

    async def go() -> None:
        async with StepRecorder(store, DAY, _clock()).step("resolve"):
            raise ValueError("no closes")

    with pytest.raises(ValueError, match="no closes"):
        asyncio.run(go())
    (run,) = store.runs
    assert run.status == "failed" and run.detail == "ValueError: no closes"


def test_a_skipped_step_says_why() -> None:
    store = _Store()

    async def go() -> None:
        async with StepRecorder(store, DAY, _clock()).step("refresh_bars") as step:
            step.skip("not a trading day")

    asyncio.run(go())
    assert (store.runs[0].status, store.runs[0].detail) == ("skipped", "not a trading day")


def test_failing_to_write_the_record_never_fails_the_step() -> None:
    done: list[bool] = []

    async def go() -> None:
        async with StepRecorder(_Store(broken=True), DAY, _clock()).step("report"):
            done.append(True)

    asyncio.run(go())
    assert done == [True]
