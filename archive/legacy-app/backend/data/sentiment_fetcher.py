from __future__ import annotations

import logging
from urllib.parse import quote_plus

import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from config import settings

logger = logging.getLogger(__name__)
_sentiment_analyzer = SentimentIntensityAnalyzer()


def _default_subreddits() -> list[str]:
    raw = getattr(settings, "REDDIT_DEFAULT_SUBREDDITS", "stocks,investing,wallstreetbets")
    return [item.strip() for item in raw.split(",") if item.strip()]


def _reddit_user_agent() -> str:
    return getattr(settings, "REDDIT_USER_AGENT", "StockSenseAI/1.0")


def _search_subreddit(subreddit: str, query: str) -> list[dict]:
    response = requests.get(
        f"https://www.reddit.com/r/{subreddit}/search.json",
        params={
            "q": query,
            "restrict_sr": 1,
            "sort": "new",
            "t": "month",
            "limit": 25,
            "raw_json": 1,
        },
        headers={"User-Agent": _reddit_user_agent()},
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    children = payload.get("data", {}).get("children", [])

    results: list[dict] = []
    for child in children:
        post = child.get("data", {}) if isinstance(child, dict) else {}
        title = str(post.get("title", "")).strip()
        body = str(post.get("selftext", "") or "").strip()
        text = title if not body else f"{title}. {body}"
        results.append(
            {
                "title": title,
                "score": _sentiment_analyzer.polarity_scores(text).get("compound", 0.0),
            }
        )

    return results


def _fetch_from_reddit(query: str) -> dict:
    if not query.strip():
        return {"compound": 0.0, "post_count": 0, "sample_titles": []}

    scores: list[float] = []
    sample_titles: list[str] = []

    for subreddit in _default_subreddits():
        try:
            results = _search_subreddit(subreddit, query)
        except Exception:
            logger.exception("Reddit fetch failed for subreddit %s", subreddit)
            continue

        for result in results:
            score = float(result.get("score", 0.0) or 0.0)
            title = str(result.get("title", "")).strip()
            if title:
                sample_titles.append(title)
            scores.append(score)

    if not scores:
        return {"compound": 0.0, "post_count": 0, "sample_titles": []}

    unique_titles = list(dict.fromkeys(sample_titles))[:5]
    compound = sum(scores) / len(scores)
    return {
        "compound": float(round(compound, 4)),
        "post_count": len(scores),
        "sample_titles": unique_titles,
    }


def fetch_reddit_sentiment(query: str) -> dict:
    try:
        return _fetch_from_reddit(query)
    except Exception:
        logger.exception("Reddit fetch failed")
        return {"compound": 0.0, "post_count": 0, "sample_titles": []}
