from __future__ import annotations

from dataclasses import dataclass

# Declarative source list (ENHANCEMENT_PLAN.md §4.1) so adding/disabling a
# feed is a one-line edit here instead of code scattered across fetchers.


@dataclass(frozen=True)
class NewsSource:
    key: str  # "moneycontrol_markets" - also the SourceState/NewsArticle.source_key
    name: str  # "Moneycontrol" - human label, stored as NewsArticle.source
    kind: str  # "rss" | "api"
    url: str  # feed/API URL; unused for "api" sources dispatched by key
    tier: int  # 1 = wire/exchange, 2 = major outlet, 3 = aggregator/blog
    region: str  # "IN" | "US" | "GLOBAL"
    fetch_body: bool  # run the body extractor on each article's own page?
    poll_minutes: int  # minimum gap between polls of this source
    implemented: bool = True  # False = declared per the plan, no fetcher wired up yet


NEWS_SOURCES: list[NewsSource] = [
    NewsSource(
        key="nse_announcements",
        name="NSE Corporate Announcements",
        kind="api",
        url="https://www.nseindia.com/api/corporate-announcements?index=equities",
        tier=1,
        region="IN",
        fetch_body=False,
        poll_minutes=20,
    ),
    NewsSource(
        key="bse_announcements",
        name="BSE Corporate Filings",
        kind="api",
        url="",
        tier=1,
        region="IN",
        fetch_body=False,
        poll_minutes=20,
        implemented=False,  # BSE's endpoint shape isn't verified yet - see §13.1
    ),
    NewsSource(
        key="moneycontrol_markets",
        name="Moneycontrol",
        kind="rss",
        url="https://www.moneycontrol.com/rss/marketreports.xml",
        tier=2,
        region="IN",
        fetch_body=True,
        poll_minutes=30,
    ),
    NewsSource(
        key="et_markets",
        name="Economic Times Markets",
        kind="rss",
        url="https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        tier=2,
        region="IN",
        fetch_body=True,
        poll_minutes=30,
    ),
    NewsSource(
        key="livemint_markets",
        name="Mint Markets",
        kind="rss",
        url="https://www.livemint.com/rss/markets",
        tier=2,
        region="IN",
        fetch_body=True,
        poll_minutes=30,
    ),
    NewsSource(
        key="business_standard_markets",
        name="Business Standard",
        kind="rss",
        url="https://www.business-standard.com/rss/markets-106.rss",
        tier=2,
        region="IN",
        fetch_body=True,
        poll_minutes=30,
    ),
    NewsSource(
        key="thehindu_business",
        name="The Hindu BusinessLine",
        kind="rss",
        url="https://www.thehindubusinessline.com/markets/feeder/default.rss",
        tier=2,
        region="IN",
        fetch_body=True,
        poll_minutes=30,
    ),
    NewsSource(
        key="finnhub_general",
        name="Finnhub",
        kind="api",
        url="",  # dispatched by key in news_crawler.py, not a plain GET
        tier=2,
        region="GLOBAL",
        fetch_body=False,
        poll_minutes=60,
    ),
]

# `yahoo_headline` (tier 3) is deliberately not listed here: it's per-ticker
# only (data/news_fetcher.py::fetch_news), not something a market-wide crawl
# can poll on its own cadence. Keep it as-is as StockDetail's fallback.


def get_source(key: str) -> NewsSource | None:
    return next((s for s in NEWS_SOURCES if s.key == key), None)


def ingestible_sources(source_keys: list[str] | None = None) -> list[NewsSource]:
    """Sources `pipeline/news_ingest.py` can actually poll right now."""
    sources = [s for s in NEWS_SOURCES if s.implemented]
    if source_keys:
        wanted = set(source_keys)
        sources = [s for s in sources if s.key in wanted]
    return sources


@dataclass(frozen=True)
class DiscoverySource:
    key: str
    name: str
    tier: int
    implemented: bool = True


# kind: "screener" sources from §4.1 / §4.8 - structured lists to notice
# tickers on, not articles to read. NSE's own JSON APIs are implemented in
# full (data/nse_client.py + data/discovery_scraper.py) since they hand back
# a real trading symbol directly; the others need either an HTML-table
# scraper tuned against the live page or Phase 2's entity linker (to turn a
# bare company name into a ticker) before they're worth wiring up.
DISCOVERY_SOURCES: list[DiscoverySource] = [
    DiscoverySource(key="nse_top_movers", name="NSE Most Active / Gainers-Losers / 52W High-Low", tier=1),
    DiscoverySource(key="moneycontrol_top_gainers", name="Moneycontrol Gainers/Losers/Most Active", tier=2, implemented=False),
    DiscoverySource(key="screener_in_screens", name="Screener.in public screens", tier=3, implemented=False),
    DiscoverySource(key="trendlyne_analyst_ratings", name="Trendlyne analyst upgrade/downgrade lists", tier=3, implemented=False),
]
