from __future__ import annotations

import os
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, HTTPException

from auth import User, get_current_user
from pipeline.discovery_ingest import ingest_discovery_signals
from pipeline.entity_link_ingest import link_pending_articles
from pipeline.news_ingest import ingest_news
from pipeline.runner import run_pipeline
from pipeline.universe_ingest import ingest_expanded_universe
from schemas import RunPipelineRequest

router = APIRouter()


def _require_cron_secret(authorization: str | None) -> None:
    secret = os.environ.get("CRON_SECRET")
    if secret and authorization != f"Bearer {secret}":
        raise HTTPException(status_code=401, detail="Unauthorized")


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
    _require_cron_secret(authorization)
    results = run_pipeline()
    return {"ran": len(results), "results": results}


@router.post("/ingest-news", summary="Crawl market-wide news sources on demand")
def trigger_news_ingest(user: User = Depends(get_current_user)):
    """Poll every implemented data/news_sources.py source once.

    Cheap relative to /run (no LLM calls, just RSS/API fetches), but still
    gated the same way - it burns each source's rate limit and, for
    fetch_body sources, one page fetch per article.
    """
    report = ingest_news()
    return asdict(report)


@router.get("/ingest-news", summary="Crawl news sources (Vercel Cron entrypoint)")
def trigger_news_ingest_cron(authorization: str | None = Header(default=None)):
    _require_cron_secret(authorization)
    report = ingest_news()
    return asdict(report)


@router.post("/ingest-discovery", summary="Scrape NSE gainers/losers/52w lists for new tickers on demand")
def trigger_discovery_ingest(user: User = Depends(get_current_user)):
    report = ingest_discovery_signals()
    return asdict(report)


@router.get("/ingest-discovery", summary="Scrape discovery signals (Vercel Cron entrypoint)")
def trigger_discovery_ingest_cron(authorization: str | None = Header(default=None)):
    _require_cron_secret(authorization)
    report = ingest_discovery_signals()
    return asdict(report)


@router.post("/link-entities", summary="Entity-link unlinked news articles to tickers on demand")
def trigger_entity_link(user: User = Depends(get_current_user)):
    """Run the §5.2 linker over every NewsArticle not yet linked.

    No LLM call for the common case (exact/fuzzy tiers only) - the Groq call
    only fires per-article when tier 3 is actually needed (ambiguous alias or
    nothing found), so this is much cheaper than /run.
    """
    report = link_pending_articles()
    return asdict(report)


@router.get("/link-entities", summary="Entity-link news articles (Vercel Cron entrypoint)")
def trigger_entity_link_cron(authorization: str | None = Header(default=None)):
    _require_cron_secret(authorization)
    report = link_pending_articles()
    return asdict(report)


@router.post("/ingest-universe", summary="Load the Nifty 500 list into the ticker universe on demand")
def trigger_universe_ingest(user: User = Depends(get_current_user)):
    report = ingest_expanded_universe()
    return asdict(report)


@router.get("/ingest-universe", summary="Load the expanded ticker universe (Vercel Cron entrypoint)")
def trigger_universe_ingest_cron(authorization: str | None = Header(default=None)):
    _require_cron_secret(authorization)
    report = ingest_expanded_universe()
    return asdict(report)
