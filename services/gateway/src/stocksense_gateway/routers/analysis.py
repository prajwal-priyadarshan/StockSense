"""Deep analysis as a durable Temporal workflow (PHASE-06 §6.1). Starting an analysis for a
snapshot that already has a run returns that run, which is the cache. A finished run returns its
stored report at once."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from stocksense_clock import IST

router = APIRouter()


class AnalysisStarted(BaseModel):
    workflow_id: str
    status: str


@router.post("/analysis", response_model=AnalysisStarted, status_code=202)
async def start_analysis(
    request: Request,
    symbol: str = Query(min_length=1, max_length=20),
    horizon: int = Query(default=5),
) -> AnalysisStarted:
    if horizon not in (1, 5, 20):
        raise HTTPException(status_code=422, detail="horizon must be 1, 5 or 20")
    state = request.app.state.app_state
    snapshot = state.clock.now().astimezone(IST).date()
    workflow_id = await state.start_analysis(symbol.upper(), horizon, snapshot)
    return AnalysisStarted(workflow_id=workflow_id, status="started")


@router.get("/analysis/{workflow_id}")
async def get_analysis(workflow_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    report = await state.analysis_repo.get(workflow_id)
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
        }
    status = await state.analysis_status(workflow_id)
    if status is None:
        raise HTTPException(status_code=404, detail="unknown analysis")
    return {"workflow_id": workflow_id, "status": status}
