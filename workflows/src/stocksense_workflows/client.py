"""Start deep-analysis runs. The workflow id is deterministic for (symbol, horizon, snapshot), so a
second request for the same snapshot joins the existing run instead of starting new work: that is
the cache (PHASE-06 §6.1)."""

from __future__ import annotations

from datetime import date
from typing import Any

from temporalio.client import Client, WorkflowHandle
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy

from stocksense_workflows.activities import AnalysisRequest
from stocksense_workflows.workflows import TASK_QUEUE

DEEP_ANALYSIS_WORKFLOW = "DeepAnalysisWorkflow"


def analysis_workflow_id(symbol: str, horizon: int, snapshot: date) -> str:
    return f"deep-{symbol.upper()}-h{horizon}-{snapshot.isoformat()}"


async def start_deep_analysis(
    client: Client, *, symbol: str, horizon: int, snapshot: date
) -> WorkflowHandle[Any, Any]:
    workflow_id = analysis_workflow_id(symbol, horizon, snapshot)
    request = AnalysisRequest(
        workflow_id=workflow_id,
        symbol=symbol.upper(),
        horizon=horizon,
        snapshot_date=snapshot.isoformat(),
    )
    handle: WorkflowHandle[Any, Any] = await client.start_workflow(
        DEEP_ANALYSIS_WORKFLOW,
        request,
        id=workflow_id,
        task_queue=TASK_QUEUE,
        id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
        id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY,
    )
    return handle
