"""The daily workflow: it runs for the day it was scheduled, however late, and alerts are a step of
their own."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Any

import pytest
from stocksense_workflows import workflows
from temporalio.exceptions import ActivityError

# Scheduled for 16:00 IST on 3 December; the worker only picked it up the next morning.
SCHEDULED = datetime(2026, 12, 3, 10, 30, tzinfo=UTC)
PICKED_UP = datetime(2026, 12, 4, 3, 0, tzinfo=UTC)


def _install(
    monkeypatch: pytest.MonkeyPatch,
    scheduled: datetime | None,
    patched: bool = True,
    failing: str = "",
) -> list[tuple[str, list[Any]]]:
    calls: list[tuple[str, list[Any]]] = []

    async def execute_activity(activity: Any, arg: Any = None, **kwargs: Any) -> dict[str, Any]:
        args = list(kwargs.get("args") or [arg])
        calls.append((activity.__name__, args))
        if activity.__name__ == "refresh_daily_bars":
            return {"written": 8}
        if activity.__name__ == "collect_news_for_day":
            if failing == "collect_news_for_day":
                raise ActivityError(
                    "feeds down",
                    scheduled_event_id=1,
                    started_event_id=2,
                    identity="w",
                    activity_type="collect_news_for_day",
                    activity_id="1",
                    retry_state=None,
                )
            return {"stored": 3}
        if activity.__name__ == "run_eod_for_day":
            return {"as_of": args[0], "beliefs": 150}
        return {"alerts": 1}

    monkeypatch.setattr(workflows.workflow, "execute_activity", execute_activity)
    monkeypatch.setattr(workflows.workflow, "patched", lambda name: patched)
    monkeypatch.setattr(workflows.workflow, "now", lambda: PICKED_UP)
    monkeypatch.setattr(workflows, "_scheduled_start", lambda: scheduled)
    return calls


def test_the_date_comes_from_the_schedule_not_from_when_the_run_happened() -> None:
    assert workflows.run_date(SCHEDULED, PICKED_UP) == date(2026, 12, 3)
    assert workflows.run_date(None, PICKED_UP) == date(2026, 12, 4)


def test_a_delayed_scheduled_run_does_the_scheduled_day(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install(monkeypatch, SCHEDULED)
    result = asyncio.run(workflows.EodWorkflow().run(None))
    assert calls == [
        ("refresh_daily_bars", ["2026-12-03", True]),
        ("collect_news_for_day", ["2026-12-03"]),
        ("run_eod_for_day", ["2026-12-03"]),
        ("run_alerts_for_day", ["2026-12-03"]),
    ]
    assert result["alerts"] == 1 and result["bars_refreshed"] == 8


def test_an_explicit_date_is_used_as_given(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install(monkeypatch, SCHEDULED)
    asyncio.run(workflows.EodWorkflow().run("2026-11-30"))
    assert calls[0] == ("refresh_daily_bars", ["2026-11-30", False])


def test_a_run_already_in_flight_keeps_its_original_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install(monkeypatch, SCHEDULED, patched=False)
    asyncio.run(workflows.EodWorkflow().run(None))
    assert calls == [("refresh_daily_bars", [None]), ("run_eod_for_day", [None])]


def test_news_collection_failing_does_not_stop_the_day(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install(monkeypatch, SCHEDULED, failing="collect_news_for_day")
    result = asyncio.run(workflows.EodWorkflow().run(None))
    assert [name for name, _ in calls][-2:] == ["run_eod_for_day", "run_alerts_for_day"]
    assert "error" in result["news"]
