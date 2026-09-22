from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

import feedparser
import httpx
from dateutil import parser as dateutil_parser
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from config import settings
from data import finnhub_news, nse_client
from data.extractor import extract_body
from data.news_sources import NewsSource

logger = logging.getLogger(__name__)

MAX_CONCURRENT_FETCHES = 5
REQUEST_TIMEOUT = 20.0


@dataclass
class RawArticle:
    title: str
    url: str
    summary: str | None
    content: str | None
    published_at: datetime | None
    source_name: str
    source_key: str
    source_tier: int


@dataclass
class SourceFetchRequest:
    source: NewsSource
    etag: str | None = None
    last_modified: str | None = None


@dataclass
class SourceFetchResult:
    source_key: str
    articles: list[RawArticle] = field(default_factory=list)
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False
    error: str | None = None


def _parse_published(entry: dict) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return datetime(*parsed[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            dt = dateutil_parser.parse(raw)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except (ValueError, OverflowError):
            return None
    return None


class _RetryableFetchError(RuntimeError):
    """A source fetch that's worth retrying (network hiccup, 5xx, etc.)."""


@retry(
    retry=retry_if_exception_type(_RetryableFetchError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
async def _get_with_retry(client: httpx.AsyncClient, url: str, headers: dict) -> httpx.Response:
    try:
        response = await client.get(url, headers=headers)
    except httpx.TransportError as exc:
        raise _RetryableFetchError(str(exc)) from exc
    if response.status_code >= 500:
        raise _RetryableFetchError(f"HTTP {response.status_code}")
    return response


async def _fetch_rss(client: httpx.AsyncClient, request: SourceFetchRequest) -> SourceFetchResult:
    source = request.source
    headers: dict[str, str] = {}
    if request.etag:
        headers["If-None-Match"] = request.etag
    if request.last_modified:
        headers["If-Modified-Since"] = request.last_modified

    try:
        response = await _get_with_retry(client, source.url, headers)
    except (_RetryableFetchError, httpx.HTTPError) as exc:
        return SourceFetchResult(source_key=source.key, error=str(exc))

    if response.status_code == 304:
        return SourceFetchResult(source_key=source.key, not_modified=True, etag=request.etag, last_modified=request.last_modified)
    if response.status_code >= 400:
        return SourceFetchResult(source_key=source.key, error=f"HTTP {response.status_code}")

    feed = await asyncio.to_thread(feedparser.parse, response.content)
    articles: list[RawArticle] = []
    for entry in feed.entries:
        url = entry.get("link")
        title = entry.get("title")
        if not url or not title:
            continue
        summary = entry.get("summary") or None
        content = None
        if source.fetch_body:
            body = await asyncio.to_thread(extract_body, url)
            content = body.text
        articles.append(
            RawArticle(
                title=title,
                url=url,
                summary=summary,
                content=content or summary,
                published_at=_parse_published(entry),
                source_name=source.name,
                source_key=source.key,
                source_tier=source.tier,
            )
        )

    return SourceFetchResult(
        source_key=source.key,
        articles=articles,
        etag=response.headers.get("ETag") or request.etag,
        last_modified=response.headers.get("Last-Modified") or request.last_modified,
    )


def _finnhub_general_to_raw(items: list[dict], source: NewsSource) -> list[RawArticle]:
    return [
        RawArticle(
            title=item["title"],
            url=item["url"],
            summary=item.get("summary"),
            content=item.get("content") or item.get("summary"),
            published_at=dateutil_parser.isoparse(item["published"]) if item.get("published") else None,
            source_name=item.get("source") or source.name,
            source_key=source.key,
            source_tier=source.tier,
        )
        for item in items
        if item.get("url") and item.get("title")
    ]


def _nse_announcements_to_raw(items: list[dict], source: NewsSource) -> list[RawArticle]:
    articles: list[RawArticle] = []
    for item in items:
        # NSE's announcement JSON uses these keys as of Sept 2026; if the
        # site reshapes them this leg starts returning [] (skip_none below),
        # not a crash - see nse_client.NSEFetchError's docstring.
        title = item.get("desc") or item.get("attchmntText") or item.get("subject")
        url = item.get("attchmntFile") or item.get("smIndustry")
        if not title or not url:
            continue
        published = None
        raw_date = item.get("an_dt") or item.get("sort_date")
        if raw_date:
            try:
                published = dateutil_parser.parse(raw_date)
            except (ValueError, OverflowError):
                published = None
        symbol = item.get("symbol") or ""
        articles.append(
            RawArticle(
                title=f"{symbol}: {title}".strip(": "),
                url=url,
                summary=title,
                content=title,
                published_at=published,
                source_name=source.name,
                source_key=source.key,
                source_tier=source.tier,
            )
        )
    return articles


async def _fetch_api(request: SourceFetchRequest) -> SourceFetchResult:
    source = request.source
    try:
        if source.key == "finnhub_general":
            items = await asyncio.to_thread(finnhub_news.fetch_general_news)
            articles = _finnhub_general_to_raw(items, source)
        elif source.key == "nse_announcements":
            items = await asyncio.to_thread(nse_client.fetch_announcements)
            articles = _nse_announcements_to_raw(items, source)
        else:
            return SourceFetchResult(source_key=source.key, error=f"no fetcher wired up for api source '{source.key}'")
    except Exception as exc:  # finnhub_news.FinnhubError, nse_client.NSEFetchError, etc.
        return SourceFetchResult(source_key=source.key, error=str(exc))

    return SourceFetchResult(source_key=source.key, articles=articles)


async def _fetch_one(client: httpx.AsyncClient, semaphore: asyncio.Semaphore, request: SourceFetchRequest) -> SourceFetchResult:
    async with semaphore:
        if request.source.kind == "rss":
            return await _fetch_rss(client, request)
        if request.source.kind == "api":
            return await _fetch_api(request)
        return SourceFetchResult(source_key=request.source.key, error=f"unknown source kind '{request.source.kind}'")


async def _fetch_all(requests: list[SourceFetchRequest]) -> list[SourceFetchResult]:
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_FETCHES)
    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT,
        headers={"User-Agent": settings.NEWS_USER_AGENT},
        follow_redirects=True,
    ) as client:
        return await asyncio.gather(*[_fetch_one(client, semaphore, request) for request in requests])


def fetch_sources(requests: list[SourceFetchRequest]) -> list[SourceFetchResult]:
    """Fetch every requested source concurrently (capped) and return once
    all of them have answered (successfully, with an error, or 304).

    Sync entrypoint - internals are async for concurrency, but the rest of
    the pipeline (SQLAlchemy `Session`) is sync, same as pipeline/runner.py.
    """
    if not requests:
        return []
    return asyncio.run(_fetch_all(requests))
