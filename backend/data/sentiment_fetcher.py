from __future__ import annotations

import logging
from statistics import mean

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from config import settings

logger = logging.getLogger(__name__)


def fetch_reddit_sentiment(query: str) -> dict:
    if not settings.REDDIT_CLIENT_ID or not settings.REDDIT_CLIENT_SECRET:
        return {"compound": 0.0, "post_count": 0, "sample_titles": []}

    try:
        import praw
    except Exception:
        return {"compound": 0.0, "post_count": 0, "sample_titles": []}

    reddit = praw.Reddit(
        client_id=settings.REDDIT_CLIENT_ID,
        client_secret=settings.REDDIT_CLIENT_SECRET,
        user_agent=settings.REDDIT_USER_AGENT,
    )

    analyzer = SentimentIntensityAnalyzer()
    subreddits = ["stocks", "investing", "wallstreetbets"]
    scores: list[float] = []
    titles: list[str] = []

    for subreddit_name in subreddits:
        subreddit = reddit.subreddit(subreddit_name)
        for post in subreddit.search(query, limit=10, sort="new"):
            title = getattr(post, "title", None)
            if not title:
                continue
            titles.append(title)
            scores.append(analyzer.polarity_scores(title)["compound"])

    return {
        "compound": float(mean(scores)) if scores else 0.0,
        "post_count": len(scores),
        "sample_titles": titles[:5],
    }
