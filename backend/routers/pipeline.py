from __future__ import annotations

from fastapi import APIRouter

from pipeline.runner import run_pipeline
from schemas import RunPipelineRequest

router = APIRouter()


@router.post("/run", summary="Run the scoring pipeline on demand")
def trigger_pipeline(payload: RunPipelineRequest | None = None):
    tickers = payload.tickers if payload else None
    results = run_pipeline(tickers=tickers)
    return {"ran": len(results), "results": results}
