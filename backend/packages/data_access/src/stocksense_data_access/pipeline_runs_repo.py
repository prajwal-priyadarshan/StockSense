"""The record of the daily pipeline (`ledger.pipeline_runs`): one row per step per attempt.

It exists so that a stalled or half-finished day can never go unnoticed: the app shows the last
completed run and how old the data is. Rows are only appended. Writing a record must never fail
the step it describes, so a broken store is logged and the pipeline carries on.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

from stocksense_data_access.postgres import PostgresPool

logger = logging.getLogger(__name__)

Status = Literal["ok", "skipped", "failed"]


@dataclass(frozen=True)
class PipelineRun:
    run_date: date  # the trading day the step was for
    step: str
    status: Status
    counts: dict[str, Any]
    detail: str | None
    started_at: datetime
    finished_at: datetime


class RunStore(Protocol):
    async def record(self, run: PipelineRun) -> None: ...


@dataclass
class Step:
    """What the running step fills in."""

    counts: dict[str, Any] = field(default_factory=dict)
    skipped: str | None = None

    def skip(self, reason: str) -> None:
        self.skipped = reason


class _Discard:
    async def record(self, run: PipelineRun) -> None:
        return None


class StepRecorder:
    def __init__(self, store: RunStore, run_date: date, now: Callable[[], datetime]) -> None:
        self._store = store
        self._run_date = run_date
        self._now = now

    @classmethod
    def silent(cls, run_date: date) -> StepRecorder:
        """A recorder that keeps nothing, for callers that do not want a record."""
        return cls(_Discard(), run_date, lambda: datetime.min.replace(tzinfo=UTC))

    @asynccontextmanager
    async def step(self, name: str) -> AsyncIterator[Step]:
        step = Step()
        started = self._now()
        try:
            yield step
        except Exception as error:
            await self._write(name, "failed", step, f"{type(error).__name__}: {error}", started)
            raise
        status: Status = "skipped" if step.skipped else "ok"
        await self._write(name, status, step, step.skipped, started)

    async def _write(
        self, name: str, status: Status, step: Step, detail: str | None, started: datetime
    ) -> None:
        run = PipelineRun(
            self._run_date, name, status, dict(step.counts), detail, started, self._now()
        )
        try:
            await self._store.record(run)
        except Exception:  # noqa: BLE001 - the record describes the step; it must not fail it
            logger.exception("pipeline_run_not_recorded", extra={"step": name, "status": status})


class PipelineRunsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def record(self, run: PipelineRun) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ledger.pipeline_runs "
                "(run_date, step, status, counts, detail, started_at, finished_at) "
                "VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7)",
                run.run_date,
                run.step,
                run.status,
                json.dumps(run.counts, default=str),
                run.detail,
                run.started_at,
                run.finished_at,
            )

    async def latest(self, step: str, status: Status = "ok") -> PipelineRun | None:
        """The most recently finished run of `step` that ended with `status`."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT run_date, step, status, counts, detail, started_at, finished_at "
                "FROM ledger.pipeline_runs WHERE step = $1 AND status = $2 "
                "ORDER BY finished_at DESC LIMIT 1",
                step,
                status,
            )
        if row is None:
            return None
        counts = row["counts"]
        return PipelineRun(
            row["run_date"],
            row["step"],
            row["status"],
            json.loads(counts) if isinstance(counts, str) else dict(counts),
            row["detail"],
            row["started_at"],
            row["finished_at"],
        )

    async def for_date(self, run_date: date) -> list[PipelineRun]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT run_date, step, status, counts, detail, started_at, finished_at "
                "FROM ledger.pipeline_runs WHERE run_date = $1 ORDER BY run_id",
                run_date,
            )
        return [
            PipelineRun(
                r["run_date"],
                r["step"],
                r["status"],
                json.loads(r["counts"]) if isinstance(r["counts"], str) else dict(r["counts"]),
                r["detail"],
                r["started_at"],
                r["finished_at"],
            )
            for r in rows
        ]
