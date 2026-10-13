"""StockSense News Scout (PHASE-05 §6.2): polls an RSS feed, dedups by content hash, tags
symbols, chunks and embeds into pgvector.

No default feed URL is configured (see `main.py`). The adapter (`rss.py`) parses any RSS 2.0
feed, but which feed you are allowed to poll automatically is a rights question this code cannot
answer for you - check the feed's own terms before pointing this at it. Google News' RSS, for
example, states in its own `<copyright>` element that the feed "is made available solely for the
purpose of rendering ... results within a personal feed reader for personal, non-commercial use"
and that "any other use ... is expressly prohibited" - unambiguously not a licence to ingest it
into a trading research pipeline, so this scout is not wired to it. A feed whose terms do permit
this (a paid news API with a commercial/developer licence, or a company's own investor-relations
press-release RSS) is a configuration change away once you have one.
"""

from stocksense_news_scout.rss import RssItem, parse_rss
from stocksense_news_scout.scout import ScoutResult, store_items

__version__ = "0.1.0"

__all__ = ["RssItem", "ScoutResult", "parse_rss", "store_items"]
