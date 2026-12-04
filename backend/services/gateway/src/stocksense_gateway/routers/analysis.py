"""Deep analysis as a durable Temporal workflow (PHASE-06 §6.1). Starting an analysis for a
snapshot that already has a run returns that run, which is the cache. A finished run returns its
stored report at once."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Path, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from stocksense_clock import IST
from stocksense_quotas import Dimension

from stocksense_gateway.auth import require_writer
from stocksense_gateway.auth import tenant_of as ctx_of
from stocksense_gateway.quota import spend
from stocksense_gateway.sse import sse_event

router = APIRouter()

# PHASE-06 §16 (2026-10-13): how often the SSE stream re-checks the workflow's progress query.
# Temporal queries are cheap (served from the worker's in-memory state, no activity/DB round
# trip), so a short interval doesn't add real load.
PROGRESS_POLL_SECONDS = 0.5


class AnalysisStarted(BaseModel):
    workflow_id: str
    status: str


@router.post("/analysis/{symbol}", response_model=AnalysisStarted, status_code=202)
async def start_analysis(
    request: Request,
    symbol: str = Path(min_length=1, max_length=20),
    horizon: int = Query(default=5),
) -> AnalysisStarted:
    if horizon not in (1, 5, 20):
        raise HTTPException(status_code=422, detail="horizon must be 1, 5 or 20")
    state = request.app.state.app_state
    ctx = require_writer(request)
    await spend(request, ctx, Dimension.DEEP_ANALYSES)
    snapshot = state.clock.now().astimezone(IST).date()
    workflow_id = await state.start_analysis(ctx, symbol.upper(), horizon, snapshot)
    return AnalysisStarted(workflow_id=workflow_id, status="started")


def _agent_views(report: dict[str, Any]) -> dict[str, Any]:
    """What each analyst said, what the Skeptic held against it, and whether any agent is missing.
    Reports saved before agents existed have neither."""
    agents = report.get("agents") or []
    return {
        "agents": agents,
        "challenges": report.get("challenges") or [],
        "partial": any(a.get("status") != "ok" for a in agents),
    }


def _owns(ctx: Any, workflow_id: str) -> bool:
    """Workflow ids embed the tenant (`deep-{tenant}-...`). Temporal is not covered by row-level
    security, so ownership is checked on the id before any status or progress query."""
    return workflow_id.startswith(f"deep-{ctx.tenant_id}-")


@router.get("/analysis/runs/{workflow_id}")
async def get_analysis(workflow_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    if not _owns(ctx, workflow_id):
        raise HTTPException(status_code=404, detail="unknown analysis")
    report = await state.analysis_repo.get(ctx, workflow_id)
    if report is not None:
        return {
            "workflow_id": report["workflow_id"],
            "status": "completed",
            "symbol": report["symbol"],
            "horizon": report["horizon"],
            "snapshot_date": report["snapshot_date"].isoformat(),
            "stages": report["stages"],
            "narrative": report["narrative"],
            "answer_source": report["answer_source"],
            "reasons": report["reasons"],
            "facts": report["facts"],
            **_agent_views(report),
        }
    status = await state.analysis_status(workflow_id)
    if status is None:
        raise HTTPException(status_code=404, detail="unknown analysis")
    return {"workflow_id": workflow_id, "status": status}


@router.get("/analysis/runs/{workflow_id}/stream")
async def stream_analysis(workflow_id: str, request: Request) -> StreamingResponse:
    """SSE progress for a run started with `POST /analysis/{symbol}`: one `stage` event for each
    stage `DeepAnalysisWorkflow.progress()` reports (each analyst reports its own as it finishes),
    then one `done` event with the completed report, or `error` if the id is unknown."""
    state = request.app.state.app_state
    ctx = ctx_of(request)
    return StreamingResponse(
        _progress_events(state, ctx, workflow_id), media_type="text/event-stream"
    )


async def _progress_events(state: Any, ctx: Any, workflow_id: str) -> AsyncIterator[bytes]:
    if not _owns(ctx, workflow_id):  # another tenant's run looks exactly like an unknown one
        yield sse_event("error", {"detail": "unknown analysis"})
        return
    seen: list[str] = []
    while True:
        report = await state.analysis_repo.get(ctx, workflow_id)
        if report is not None:
            yield sse_event(
                "done",
                {
                    "workflow_id": report["workflow_id"],
                    "narrative": report["narrative"],
                    "answer_source": report["answer_source"],
                    "stages": report["stages"],
                    **_agent_views(report),
                },
            )
            return
        stages = await state.analysis_progress(workflow_id)
        if stages is None:
            yield sse_event("error", {"detail": "unknown analysis"})
            return
        for stage in stages[len(seen) :]:
            yield sse_event("stage", {"stage": stage})
        seen = stages
        await asyncio.sleep(PROGRESS_POLL_SECONDS)
