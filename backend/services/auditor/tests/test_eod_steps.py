"""The daily cycle records each of its steps, and a run for a day that has since been overtaken is
labelled a backfill."""

import asyncio
from datetime import UTC, date, datetime
from typing import Any

import pytest
from stocksense_auditor import eod
from stocksense_data_access.pipeline_runs_repo import PipelineRun, StepRecorder

DAY = date(2026, 12, 3)
NOW = datetime(2026, 12, 3, 10, 45, tzinfo=UTC)


class _Store:
    def __init__(self) -> None:
        self.runs: list[PipelineRun] = []

    async def record(self, run: PipelineRun) -> None:
        self.runs.append(run)


def _stub(monkeypatch: pytest.MonkeyPatch, resolve_error: bool = False) -> None:
    async def issue(*args: Any) -> dict[Any, Any]:
        args[-1].issued = 150
        return {}

    async def resolve(*args: Any) -> None:
        if resolve_error:
            raise RuntimeError("no closes")
        args[-1].resolved, args[-1].pending_maturity = 200, 14

    async def aggregate(store: Any, producer: Any, summary: Any) -> None:
        return None

    monkeypatch.setattr(eod, "ForecastsRepository", lambda pool: object())
    monkeypatch.setattr(eod, "_issue", issue)
    monkeypatch.setattr(eod, "_resolve", resolve)
    monkeypatch.setattr(eod, "_aggregate", aggregate)
    monkeypatch.setattr(eod, "current_regime", lambda closes, as_of: None)


def _run(store: _Store) -> Any:
    return asyncio.run(
        eod.run_eod(
            DAY,
            pool=object(),  # type: ignore[arg-type]
            holidays=frozenset(),
            production={},
            producer=None,
            report_dir=None,
            known_time=NOW,
            closes={},
            recorder=StepRecorder(store, DAY, lambda: NOW),
        )
    )


def test_each_step_of_the_cycle_is_recorded_with_its_counts(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _stub(monkeypatch)
    store = _Store()
    _run(store)
    assert [(r.step, r.status) for r in store.runs] == [
        ("forecasts", "ok"),
        ("beliefs", "skipped"),  # no histories given
        ("agents", "skipped"),
        ("resolve", "ok"),
        ("calibration", "ok"),
        ("cycle", "ok"),  # the whole day is done; the app reads this one
    ]
    assert store.runs[0].counts == {"issued": 150, "failed": 0}
    assert store.runs[3].counts == {"resolved": 200, "awaiting_close": 14}


def test_a_failing_step_is_recorded_and_stops_the_cycle(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _stub(monkeypatch, resolve_error=True)
    store = _Store()
    with pytest.raises(RuntimeError):
        _run(store)
    assert [(r.step, r.status) for r in store.runs][-1] == ("resolve", "failed")


def test_a_run_is_live_until_a_later_session_has_closed() -> None:
    sessions = {date(2026, 12, 2), date(2026, 12, 3)}
    assert eod.run_origin(date(2026, 12, 3), sessions) == "live"
    assert eod.run_origin(date(2026, 12, 2), sessions) == "backfill"
