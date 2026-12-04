"""The pipeline record against a real database: written, read back, newest first."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from stocksense_data_access import PostgresPool
from stocksense_data_access.pipeline_runs_repo import PipelineRun, PipelineRunsRepository

from tests.integration.conftest import _with_pool

DAY = date(2026, 12, 4)
AT = datetime(2026, 12, 4, 10, 30, tzinfo=UTC)


def _run(step: str, status: str, minutes: int) -> PipelineRun:
    finished = AT + timedelta(minutes=minutes)
    return PipelineRun(DAY, step, status, {"issued": minutes}, None, AT, finished)  # type: ignore[arg-type]


def test_runs_are_read_back_and_latest_ignores_other_statuses(scratch_dsn: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = PipelineRunsRepository(pool)
        assert await repo.latest("forecasts") is None
        for run in (_run("forecasts", "ok", 1), _run("forecasts", "failed", 5)):
            await repo.record(run)
        latest = await repo.latest("forecasts")
        assert latest is not None and latest.counts == {"issued": 1}
        assert [r.status for r in await repo.for_date(DAY)] == ["ok", "failed"]

    _with_pool(scratch_dsn, go)
