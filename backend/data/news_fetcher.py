from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import quote_plus

import feedparser
import requests
from bs4 import BeautifulSoup

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None  # type: ignore

from config import settings
from data import finnhub_news

logger = logging.getLogger(__name__)


def _article_text(url: str) -> str | None:
    try:
        response = requests.get(
            url,
            headers={"User-Agent": settings.NEWS_USER_AGENT},
            timeout=20,
        )
        response.raise_for_status()
        html = response.text
        if trafilatura is not None:
            text = trafilatura.extract(html, include_comments=False, include_tables=False)
            if text:
                return text.strip()
        soup = BeautifulSoup(html, "html.parser")
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        joined = "\n".join([paragraph for paragraph in paragraphs if paragraph])
        return joined.strip() or None
    except Exception:
        return None


def _fetch_news_yahoo(ticker: str, days: int, limit: int) -> list[dict]:
    """Fallback source: Yahoo Finance's per-symbol RSS headline feed.

    Note this feed goes stale for long stretches (and for many non-US symbols
    it is months behind), which is why Finnhub is tried first.
    """
    feed_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(ticker)}&region=US&lang=en-US"
    feed = feedparser.parse(feed_url)
    cutoff = datetime.now(timezone.utc).timestamp() - days * 24 * 60 * 60

    items: list[dict] = []
    # Filter before slicing - slicing first would throw away fresh entries
    # whenever the feed is not sorted newest-first.
    for entry in feed.entries:
        if len(items) >= limit:
            break

        published_ts = None
        if getattr(entry, "published_parsed", None):
            published_ts = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).timestamp()
        if published_ts is not None and published_ts < cutoff:
            continue

        url = getattr(entry, "link", None)
        if not url:
            continue

        items.append(
            {
                "title": getattr(entry, "title", ""),
                "summary": getattr(entry, "summary", ""),
                "published": getattr(entry, "published", None),
                "url": url,
                "content": _article_text(url),
                "source": "Yahoo Finance",
            }
        )

    return items


def fetch_news(ticker: str, days: int = 7, limit: int = 5) -> list[dict]:
    """Recent headlines for a ticker.

    Finnhub is the primary source when FINNHUB_API_KEY is set; Yahoo's RSS
    feed is the keyless fallback.
    """
    if finnhub_news.configured():
        try:
            items = finnhub_news.fetch_company_news(ticker, days=days, limit=limit)
            if items:
                return items
            logger.info("Finnhub returned no news for %s in the last %sd; trying Yahoo", ticker, days)
        except Exception as exc:
            logger.warning("Finnhub news failed for %s (%s); falling back to Yahoo", ticker, exc)

    return _fetch_news_yahoo(ticker, days=days, limit=limit)
