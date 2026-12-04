"""One collection pass: read the configured feeds, group the news into stories, and read the new
documents for company events."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from typing import Any, Final

import httpx
from stocksense_clock import Clock
from stocksense_config import Settings
from stocksense_data_access import DocumentsRepository, PostgresPool
from stocksense_data_access.news_repo import NewsRepository
from stocksense_documents import embed
from stocksense_documents.companies import load_company_names
from stocksense_llm_client import (
    NO_ENDPOINT,
    LLMGateway,
    LLMRequest,
    LLMResponse,
    OpenAICompatibleProvider,
    recorder_for,
)
from stocksense_llm_client.gateway import CallRecorder, LLMProvider

from stocksense_news_scout.extract import extract_pending
from stocksense_news_scout.ingest import cluster_recent, ingest_feeds
from stocksense_news_scout.rss import fetch_rss
from stocksense_news_scout.sources import parse_feeds

BACKEND = Path(__file__).resolve().parents[5]
COMPANY_NAMES = BACKEND / "universes" / "company_names.csv"
RECORDED_CALLS = BACKEND / "logs" / "llm" / "extraction.jsonl"
# Says what is asking, and nothing about who runs it.
USER_AGENT: Final = "StockSense/0.1 (research feed reader)"
STORY_WINDOW: Final = timedelta(days=4)
RATE_LIMIT_TRIES: Final = 4
LONGEST_WAIT_SECONDS: Final = 60.0


class PatientProvider:
    """Free model tiers refuse calls that come too fast; wait as long as they ask, a few times."""

    def __init__(
        self, inner: LLMProvider, *, wait: Callable[[float], Awaitable[None]] = asyncio.sleep
    ) -> None:
        self._inner = inner
        self._wait = wait

    async def complete(self, request: LLMRequest) -> LLMResponse:
        for attempt in range(1, RATE_LIMIT_TRIES):
            try:
                return await self._inner.complete(request)
            except httpx.HTTPStatusError as error:
                if error.response.status_code != 429:
                    raise
                asked = error.response.headers.get("retry-after", "")
                seconds = float(asked) if asked.replace(".", "", 1).isdigit() else 10.0 * attempt
                await self._wait(min(seconds, LONGEST_WAIT_SECONDS))
        return await self._inner.complete(request)


def _gateway(settings: Settings, clock: Clock) -> LLMGateway | None:
    if not settings.llm_model or not (settings.llm_base_url or settings.llm_replay):
        return None
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    price = (settings.llm_price_input_per_million_usd, settings.llm_price_output_per_million_usd)
    provider = OpenAICompatibleProvider(
        settings.llm_base_url or NO_ENDPOINT, key, price_per_million_tokens=price
    )
    return LLMGateway(
        PatientProvider(provider),
        clock=clock,
        daily_budget_usd=settings.llm_daily_budget_usd or 0.0,
        price_per_million_tokens=price,
        recorder=recorder_for(settings.llm_record_path) or CallRecorder(RECORDED_CALLS),
        replay=settings.llm_replay,
    )


async def collect_news(settings: Settings, pool: PostgresPool, clock: Clock) -> dict[str, Any]:
    """Safe to run as often as liked: a document is stored once and read once."""
    sources = parse_feeds(settings.news_feeds)
    if not sources:
        return {"skipped": "no feeds are configured (NEWS_FEEDS)"}
    repo = NewsRepository(pool)
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        results = await ingest_feeds(
            sources,
            fetch=lambda url: fetch_rss(url, client=client),
            documents=DocumentsRepository(pool),
            feeds=repo,
            names=load_company_names(COMPANY_NAMES),
            clock=clock,
        )
    clustered = await cluster_recent(repo, since=clock.now() - STORY_WINDOW, embed=embed)
    extraction = await extract_pending(
        repo,
        gateway=_gateway(settings, clock),
        model=settings.llm_model or "",
        clock=clock,
        limit=settings.news_extraction_limit,
    )
    return {
        "feeds": [asdict(r) for r in results],
        "stored": sum(r.stored for r in results),
        "failed_feeds": [r.name for r in results if r.status == "failed"],
        "clustered": clustered,
        **extraction.as_dict(),
    }
