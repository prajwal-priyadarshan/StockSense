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


def fetch_news(ticker: str) -> list[dict]:
    feed_url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(ticker)}&region=US&lang=en-US"
    feed = feedparser.parse(feed_url)
    items: list[dict] = []
    cutoff = datetime.now(timezone.utc).timestamp() - 7 * 24 * 60 * 60

    for entry in feed.entries[:5]:
        published_ts = None
        if getattr(entry, "published_parsed", None):
            published_ts = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).timestamp()
        if published_ts is not None and published_ts < cutoff:
            continue

        url = getattr(entry, "link", None)
        title = getattr(entry, "title", "")
        if not url:
            continue

        items.append(
            {
                "title": title,
                "summary": getattr(entry, "summary", ""),
                "published": getattr(entry, "published", None),
                "url": url,
                "content": _article_text(url),
            }
        )

    return items
