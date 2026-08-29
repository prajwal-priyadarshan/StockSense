from __future__ import annotations

import os

from fastapi import APIRouter, Depends, Header, HTTPException

from auth import User, get_current_user
from pipeline.runner import run_pipeline
from schemas import RunPipelineRequest

router = APIRouter()


@router.post("/run", summary="Run the scoring pipeline on demand")
def trigger_pipeline(
    payload: RunPipelineRequest | None = None,
    user: User = Depends(get_current_user),
):
    """Score the whole active universe on demand.

    The costliest endpoint in the app - one LLM call per tracked ticker - so it
    requires a signed-in Supabase user. The unattended nightly run comes in
    through the GET variant below, authenticated by CRON_SECRET instead.
    """
    tickers = payload.tickers if payload else None
    results = run_pipeline(tickers=tickers)
    return {"ran": len(results), "results": results}


@router.get("/run", summary="Run the scoring pipeline (Vercel Cron entrypoint)")
def trigger_pipeline_cron(authorization: str | None = Header(default=None)):
    """GET variant for Vercel Cron, which can only call GET endpoints.

    If CRON_SECRET is set, Vercel signs cron requests with
    `Authorization: Bearer <CRON_SECRET>` — verify it so this endpoint can't
    be used by randoms to burn your Groq/Finnhub quota. No local scheduler
    runs on serverless (see backend/main.py), so this is the only thing
    that keeps the nightly scoring pipeline running once deployed there.
    """
    secret = os.environ.get("CRON_SECRET")
    if secret and authorization != f"Bearer {secret}":
        raise HTTPException(status_code=401, detail="Unauthorized")

    results = run_pipeline()
    return {"ran": len(results), "results": results}
