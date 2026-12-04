"""Durable workflows (PHASE-06 §6.1-6.2). A workflow only sequences activities and records its
progress, so it can be replayed after a worker restart and resume at the first unfinished step.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy, SearchAttributeKey
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from stocksense_agents.analysts import ANALYSTS
    from stocksense_clock import IST

    from stocksense_workflows.activities import (
        AnalysisRequest,
        collect_news_for_day,
        critique_report,
        narrate_analysis,
        pin_snapshot,
        read_belief_facts,
        refresh_daily_bars,
        run_agent,
        run_alerts_for_day,
        run_eod_for_day,
        save_analysis_report,
        skeptic_review,
    )

TASK_QUEUE = "stocksense"
_PHASE_5 = "deep-critique-step"
RETRY = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=5)
# An analyst that keeps failing is reported as failed soon, so the others' report is not held up.
AGENT_RETRY = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=2)
AGENT_NAMES = tuple(a.name for a in ANALYSTS)
NEWS_RETRY = RetryPolicy(initial_interval=timedelta(seconds=30), maximum_attempts=2)
# The broker publishes a session's daily candle some time after the close. Waiting for it is the
# normal case, so the refresh retries patiently (5, 7.5, 11, 17, then every 20 minutes) for roughly
# four hours before the run is reported as failed.
REFRESH_RETRY = RetryPolicy(
    initial_interval=timedelta(minutes=5),
    backoff_coefficient=1.5,
    maximum_interval=timedelta(minutes=20),
    maximum_attempts=12,
)


@workflow.defn(name="DeepAnalysisWorkflow")
class DeepAnalysisWorkflow:
    """Pin the day, run every analyst side by side, let the Skeptic review them, read the belief,
    narrate, and save. One agent failing leaves a report labelled partial, never a failed run."""

    def __init__(self) -> None:
        self._stages: list[str] = []

    async def _analyst(
        self, request: AnalysisRequest, agent: str, data_through: str
    ) -> dict[str, Any]:
        try:
            report: dict[str, Any] = await workflow.execute_activity(
                run_agent,
                args=[request, agent, data_through],
                start_to_close_timeout=timedelta(seconds=90),
                retry_policy=AGENT_RETRY,
            )
        except ActivityError as error:
            report = {
                "agent": agent,
                "status": "failed",
                "stance": "neutral",
                "summary": f"the agent could not run: {error.cause or error}",
                "as_of": data_through,
                "evidence": [],
                "metrics": {},
            }
        self._stages.append(f"agent:{agent}:{report['status']}")
        return report

    @workflow.run
    async def run(self, request: AnalysisRequest) -> dict[str, Any]:
        self._stages.append("pin_snapshot")
        snapshot: dict[str, Any] = await workflow.execute_activity(
            pin_snapshot,
            request,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        self._stages.append("run_analysts")
        reports = list(
            await asyncio.gather(
                *(self._analyst(request, name, snapshot["data_through"]) for name in AGENT_NAMES)
            )
        )
        self._stages.append("skeptic_review")
        challenges: list[dict[str, str]] = await workflow.execute_activity(
            skeptic_review,
            args=[request, reports, snapshot["sessions_behind"]],
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        self._stages.append("read_belief")
        facts: list[str] = await workflow.execute_activity(
            read_belief_facts,
            request,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        facts = [
            *facts,
            *(f"The {r['agent']} analyst: {r['summary']}" for r in reports if r["status"] == "ok"),
            *(f"The skeptic notes that {c['rationale']}." for c in challenges),
        ]
        self._stages.append("narrate")
        result: dict[str, Any] = await workflow.execute_activity(
            narrate_analysis,
            args=[request, facts],
            # A worker that dies mid-activity is only retried after this timeout, so keep it
            # close to the longest a model call should take.
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RETRY,
        )
        if workflow.patched(_PHASE_5) and result["source"] == "llm":
            self._stages.append("critique")
            try:
                advice: list[dict[str, str]] = await workflow.execute_activity(
                    critique_report,
                    args=[result["text"], facts],
                    start_to_close_timeout=timedelta(seconds=30),
                    retry_policy=AGENT_RETRY,
                )
                challenges = [*challenges, *advice]
            except ActivityError:
                pass  # advice is optional; the report stands without it
        missing = [r["agent"] for r in reports if r["status"] != "ok"]
        if missing:
            result["reasons"] = [
                *result["reasons"],
                f"partial report: no view from {', '.join(missing)}",
            ]
        result.update(agents=reports, challenges=challenges, partial=bool(missing))
        self._stages.append("save")
        await workflow.execute_activity(
            save_analysis_report,
            args=[request, [*self._stages], result],
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        self._stages.append("done")
        return {"workflow_id": request.workflow_id, "stages": list(self._stages), **result}

    @workflow.query
    def progress(self) -> list[str]:
        return list(self._stages)


_SCHEDULED_START = SearchAttributeKey.for_datetime("TemporalScheduledStartTime")
# Marks histories written by the workflow before it took the scheduled date and ran alerts as their
# own step, so a run already in flight when the worker is upgraded replays unchanged.
_PHASE_1 = "eod-scheduled-date-and-alerts-step"
_PHASE_3 = "eod-collect-news-step"


def _scheduled_start() -> datetime | None:
    """When the schedule meant this run to start, or None for a run started by hand."""
    return workflow.info().typed_search_attributes.get(_SCHEDULED_START)


def run_date(scheduled: datetime | None, now: datetime) -> date:
    """The trading day a run is for: the day it was scheduled, however late it was picked up."""
    return (scheduled or now).astimezone(IST).date()


@workflow.defn(name="EodWorkflow")
class EodWorkflow:
    @workflow.run
    async def run(self, as_of_iso: str | None) -> dict[str, Any]:
        current = workflow.patched(_PHASE_1)
        day = as_of_iso
        if current and day is None:
            day = run_date(_scheduled_start(), workflow.now()).isoformat()
        # A date taken from the schedule still heals missed bars when that day was closed.
        refresh_args: list[Any] = [day, as_of_iso is None] if current else [as_of_iso]
        refreshed: dict[str, Any] = await workflow.execute_activity(
            refresh_daily_bars,
            args=refresh_args,
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=REFRESH_RETRY,
        )
        if refreshed.get("skipped"):
            return refreshed
        news: dict[str, Any] = {}
        if day is not None and workflow.patched(_PHASE_3):
            try:
                news = await workflow.execute_activity(
                    collect_news_for_day,
                    day,
                    start_to_close_timeout=timedelta(minutes=20),
                    retry_policy=NEWS_RETRY,
                )
            except ActivityError as error:
                # News is one agent's input: without it the day still runs, and says so.
                news = {"error": str(error.cause or error)}
        result: dict[str, Any] = await workflow.execute_activity(
            run_eod_for_day,
            day,
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RETRY,
        )
        if result.get("skipped"):
            return result
        if current and day is not None:
            # Its own step: a failing alert pass retries without recomputing the day.
            alerts: dict[str, Any] = await workflow.execute_activity(
                run_alerts_for_day,
                day,
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=RETRY,
            )
            result.update(alerts)
        result["bars_refreshed"] = refreshed["written"]
        if news:
            result["news"] = {k: v for k, v in news.items() if k != "feeds"}
        return result
