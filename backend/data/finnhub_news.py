from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import requests

from config import settings

logger = logging.getLogger(__name__)

BASE_URL = "https://finnhub.io/api/v1"


class FinnhubError(RuntimeError):
    """Raised when Finnhub answers but refuses to serve the request."""


def configured() -> bool:
    return bool(settings.FINNHUB_API_KEY)


def _get(path: str, params: dict) -> object:
    """Call Finnhub and turn its error codes into something readable.

    Finnhub signals a bad key with 401 and an out-of-plan symbol (any non-US
    exchange on the free tier) with 403, both with an empty-ish body - without
    this the caller just sees a generic HTTPError and can't tell the two apart.
    """
    response = requests.get(
        f"{BASE_URL}{path}",
        params={**params, "token": settings.FINNHUB_API_KEY},
        timeout=20,
    )

    if response.status_code == 401:
        raise FinnhubError("Finnhub rejected the API key (401) - check FINNHUB_API_KEY")
    if response.status_code == 403:
        raise FinnhubError(
            "Finnhub returned 403 - this symbol/endpoint is not on your plan "
            "(the free tier only covers US exchanges)"
        )
    if response.status_code == 429:
        raise FinnhubError("Finnhub rate limit hit (429) - free tier allows 60 calls/minute")

    response.raise_for_status()
    return response.json()


def to_finnhub_symbol(ticker: str) -> str:
    """Map an app ticker onto the symbol Finnhub expects.

    yfinance and Finnhub agree on plain US tickers (AAPL) and on the
    `SYMBOL.NS` form for NSE, so this is currently a pass-through - it exists
    so the mapping has one home if a venue ever disagrees.
    """
    return ticker.strip().upper()


def fetch_company_news(ticker: str, days: int = 7, limit: int = 10) -> list[dict]:
    """Recent company news headlines for a ticker, newest first.

    Returns [] rather than raising when no key is set, so the caller can fall
    back to another source; genuine API failures raise FinnhubError.
    """
    if not configured():
        return []

    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=max(days, 1))

    payload = _get(
        "/company-news",
        {
            "symbol": to_finnhub_symbol(ticker),
            "from": start.isoformat(),
            "to": end.isoformat(),
        },
    )

    if not isinstance(payload, list):
        return []

    articles = sorted(payload, key=lambda item: item.get("datetime") or 0, reverse=True)

    items: list[dict] = []
    for article in articles[:limit]:
        url = article.get("url")
        headline = article.get("headline")
        if not url or not headline:
            continue

        published = None
        if article.get("datetime"):
            published = datetime.fromtimestamp(article["datetime"], tz=timezone.utc).isoformat()

        summary = (article.get("summary") or "").strip()
        items.append(
            {
                "title": headline,
                "summary": summary,
                "published": published,
                "url": url,
                # Finnhub only ships a summary, not the article body. Use it as
                # the content so downstream consumers see one consistent shape.
                "content": summary or None,
                "source": article.get("source") or "Finnhub",
            }
        )

    return items


def fetch_general_news(limit: int = 40) -> list[dict]:
    """Market-wide headlines (not scoped to one ticker) - Finnhub's
    `/news?category=general` endpoint, used by the news_key market crawl
    (ENHANCEMENT_PLAN.md §4.1's `finnhub_general` source).

    Returns [] rather than raising when no key is set, matching
    `fetch_company_news`; genuine API failures raise FinnhubError.
    """
    if not configured():
        return []

    payload = _get("/news", {"category": "general"})
    if not isinstance(payload, list):
        return []

    articles = sorted(payload, key=lambda item: item.get("datetime") or 0, reverse=True)

    items: list[dict] = []
    for article in articles[:limit]:
        url = article.get("url")
        headline = article.get("headline")
        if not url or not headline:
            continue

        published = None
        if article.get("datetime"):
            published = datetime.fromtimestamp(article["datetime"], tz=timezone.utc).isoformat()

        summary = (article.get("summary") or "").strip()
        items.append(
            {
                "title": headline,
                "summary": summary,
                "published": published,
                "url": url,
                "content": summary or None,
                "source": article.get("source") or "Finnhub",
            }
        )

    return items
