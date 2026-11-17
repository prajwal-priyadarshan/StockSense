"""Start deep-analysis runs. The workflow id is deterministic for (tenant, symbol, horizon,
snapshot), so a second request by the same tenant for the same snapshot joins the existing run
instead of starting new work: that is the cache (PHASE-06 §6.1). The tenant is part of the id so
one tenant can never join, or be answered from, another tenant's run (sharing across tenants is
ADR-0019, not yet built)."""

from __future__ import annotations

from datetime import date
from typing import Any

from temporalio.client import Client, WorkflowHandle
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from stocksense_workflows.activities import AnalysisRequest
from stocksense_workflows.workflows import TASK_QUEUE

DEEP_ANALYSIS_WORKFLOW = "DeepAnalysisWorkflow"
EOD_WORKFLOW = "EodWorkflow"


def analysis_workflow_id(tenant_id: str, symbol: str, horizon: int, snapshot: date) -> str:
    return f"deep-{tenant_id}-{symbol.upper()}-h{horizon}-{snapshot.isoformat()}"


def eod_workflow_id(as_of: date) -> str:
    return f"eod-{as_of.isoformat()}"


async def start_deep_analysis(
    client: Client, *, tenant_id: str, symbol: str, horizon: int, snapshot: date
) -> WorkflowHandle[Any, Any]:
    workflow_id = analysis_workflow_id(tenant_id, symbol, horizon, snapshot)
    request = AnalysisRequest(
        workflow_id=workflow_id,
        symbol=symbol.upper(),
        horizon=horizon,
        snapshot_date=snapshot.isoformat(),
        tenant_id=tenant_id,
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


async def start_eod_refresh(client: Client, as_of: date) -> WorkflowHandle[Any, Any]:
    """Start (or join - running, or already finished) today's `EodWorkflow` (PHASE-06 §16
    2026-10-13: chat's fast-refresh hook for a stale belief). `run_eod_for_day` is idempotent, so
    joining an existing run rather than starting a second one is always safe - this call returns
    once Temporal has accepted the start, not once the run finishes, so a caller (chat) is never
    blocked waiting for a full day's recompute.

    `USE_EXISTING` only joins a *running* execution; a second start after the first already
    *completed* raises `WorkflowAlreadyStartedError` (the same latent gap `start_deep_analysis`
    has, surfaced here because this workflow id is reused far more often - every stale-belief
    chat question on a day whose EOD already ran would hit it), so that case falls back to the
    existing handle by id rather than propagating."""
    workflow_id = eod_workflow_id(as_of)
    try:
        handle: WorkflowHandle[Any, Any] = await client.start_workflow(
            EOD_WORKFLOW,
            as_of.isoformat(),
            id=workflow_id,
            task_queue=TASK_QUEUE,
            id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
            id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY,
        )
    except WorkflowAlreadyStartedError:
        handle = client.get_workflow_handle(workflow_id)
    return handle
