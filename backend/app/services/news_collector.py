from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

try:
    import feedparser
except Exception:  # pragma: no cover
    feedparser = None  # type: ignore

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None  # type: ignore

from app.db.serializers import serialize_mongo_doc
from app.db.session import news_collection
from app.models.news import NewsArticleSchema

DEFAULT_HEADERS = {
    "User-Agent": os.getenv(
        "NEWS_USER_AGENT",
        "StockSenseAI/1.0 (+https://example.com; contact=dev@example.com)",
    )
}

DEFAULT_RSS_FEEDS = [
    {
        "name": "Moneycontrol",
        "url": "https://www.moneycontrol.com/rss/marketreports.xml",
    },
    {
        "name": "Business Standard",
        "url": "https://www.business-standard.com/rss/markets-106.rss",
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fingerprint(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def _article_domain(url: str) -> str:
    return urlparse(url).netloc.lower()


def extract_article_text(url: str) -> str | None:
    """Extract clean article text from a URL.

    Prefers trafilatura when available; falls back to BeautifulSoup text.
    """
    try:
        response = requests.get(url, headers=DEFAULT_HEADERS, timeout=20)
        response.raise_for_status()
        html = response.text

        if trafilatura is not None:
            downloaded = trafilatura.extract(html, include_comments=False, include_tables=False)
            if downloaded:
                return downloaded.strip()

        soup = BeautifulSoup(html, "html.parser")
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        article_text = "\n".join([p for p in paragraphs if p])
        return article_text.strip() or None
    except Exception:
        return None


def _normalize_feed_entries(feed_url: str, feed_name: str) -> list[dict]:
    if feedparser is None:
        raise RuntimeError("feedparser is required for RSS ingestion")

    feed = feedparser.parse(feed_url)
    items: list[dict] = []

    for entry in feed.entries[:25]:
        url = getattr(entry, "link", None)
        title = getattr(entry, "title", None)
        if not url or not title:
            continue

        published_at = None
        if getattr(entry, "published", None):
            published_at = entry.published
        elif getattr(entry, "updated", None):
            published_at = entry.updated

        summary = getattr(entry, "summary", None)
        article_text = extract_article_text(url)

        items.append(
            {
                "source": feed_name,
                "url": url,
                "title": title,
                "published_at": published_at,
                "summary": summary,
                "content": article_text,
                "stock_symbols": [],
                "sentiment": None,
                "collected_from": "rss",
                "source_domain": _article_domain(url),
                "fingerprint": _fingerprint(url),
                "collected_at": _now_iso(),
            }
        )

    return items


async def collect_news_from_feeds(feeds: list[dict] | None = None) -> list[dict]:
    feeds = feeds or DEFAULT_RSS_FEEDS
    collected: list[dict] = []

    for feed in feeds:
        collected.extend(_normalize_feed_entries(feed["url"], feed["name"]))

    stored: list[dict] = []
    for article in collected:
        article_schema = NewsArticleSchema(
            source=article["source"],
            url=article["url"],
            title=article["title"],
            published_at=article.get("published_at"),
            summary=article.get("summary"),
            content=article.get("content"),
            stock_symbols=article.get("stock_symbols", []),
            sentiment=article.get("sentiment"),
            collected_from=article.get("collected_from", "rss"),
        )
        await news_collection.update_one(
            {"fingerprint": article["fingerprint"]},
            {
                "$set": {
                    **article_schema.dict(),
                    "source_domain": article["source_domain"],
                    "fingerprint": article["fingerprint"],
                    "collected_at": article["collected_at"],
                }
            },
            upsert=True,
        )
        stored.append(article)

    return stored


async def get_recent_news(limit: int = 20) -> list[dict]:
    cursor = news_collection.find().sort("collected_at", -1).limit(max(1, min(limit, 100)))
    items: list[dict] = []
    async for doc in cursor:
        items.append(serialize_mongo_doc(doc))
    return items
