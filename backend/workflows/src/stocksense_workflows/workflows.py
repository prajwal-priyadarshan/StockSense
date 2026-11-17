"""Durable workflows (PHASE-06 §6.1-6.2). A workflow only sequences activities and records its
progress, so it can be replayed after a worker restart and resume at the first unfinished step.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from temporalio.workflow import ParentClosePolicy

    from stocksense_workflows.activities import (
        AnalysisRequest,
        gather_belief_facts,
        narrate_analysis,
        propose_trades_for_day,
        refresh_daily_bars,
        run_eod_for_day,
        save_analysis_report,
    )
    from stocksense_workflows.trading import TradeProposalWorkflow
    from stocksense_workflows.trading_activities import ProposalRef

TASK_QUEUE = "stocksense"
RETRY = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=5)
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
    def __init__(self) -> None:
        self._stages: list[str] = []

    @workflow.run
    async def run(self, request: AnalysisRequest) -> dict[str, Any]:
        self._stages.append("gathering")
        facts = await workflow.execute_activity(
            gather_belief_facts,
            request,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        self._stages.append("narrating")
        result: dict[str, Any] = await workflow.execute_activity(
            narrate_analysis,
            args=[request, facts],
            # A worker that dies mid-activity is only retried after this timeout, so keep it
            # close to the longest a model call should take.
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RETRY,
        )
        self._stages.append("saving")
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


@workflow.defn(name="EodWorkflow")
class EodWorkflow:
    @workflow.run
    async def run(self, as_of_iso: str | None) -> dict[str, Any]:
        refreshed: dict[str, Any] = await workflow.execute_activity(
            refresh_daily_bars,
            as_of_iso,
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=REFRESH_RETRY,
        )
        if refreshed.get("skipped"):
            return refreshed
        result: dict[str, Any] = await workflow.execute_activity(
            run_eod_for_day,
            as_of_iso,
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RETRY,
        )
        if result.get("skipped"):
            return result
        proposed: dict[str, Any] = await workflow.execute_activity(
            propose_trades_for_day,
            result["as_of"],
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=RETRY,
        )
        proposal_ids: list[str] = proposed["proposal_ids"]
        for proposal_id in proposal_ids:
            # Each proposal waits for its own approval. ABANDON keeps the approval window open
            # after this daily run has finished, and the id stops a re-run starting a second one.
            await workflow.start_child_workflow(
                TradeProposalWorkflow.run,
                ProposalRef(proposal_id, tenant_id=proposed["tenant_id"]),
                id=f"trade-{proposal_id}",
                parent_close_policy=ParentClosePolicy.ABANDON,
            )
        result["proposals_awaiting_approval"] = len(proposal_ids)
        result["bars_refreshed"] = refreshed["written"]
        return result
