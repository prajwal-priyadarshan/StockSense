"""Smoke-check every external dependency the pipeline relies on.

Run from the backend/ directory so .env and the package imports resolve:

    python -m scripts.check_integrations
    python -m scripts.check_integrations AAPL
"""

from __future__ import annotations

import sys

from config import settings
from data import finnhub_news
from data.fundamentals_fetcher import fetch_fundamentals
from data.news_fetcher import fetch_news
from data.price_fetcher import fetch_price_range
from data.sentiment_fetcher import fetch_reddit_sentiment


def _mask(secret: str | None) -> str:
    if not secret:
        return "NOT SET"
    return f"set ({secret[:4]}...{secret[-4:]}, {len(secret)} chars)"


def main(ticker: str) -> int:
    failures = 0

    print(f"Checking integrations against {ticker}\n")
    print(f"  FINNHUB_API_KEY : {_mask(settings.FINNHUB_API_KEY)}")
    print(f"  GROQ_API_KEY    : {_mask(settings.GROQ_API_KEY)}")
    print(f"  DATABASE        : {settings.DATABASE_URL or settings.SQLITE_URL}\n")

    print("[1] Finnhub company news")
    if not finnhub_news.configured():
        print("    SKIP - no FINNHUB_API_KEY, news falls back to Yahoo RSS")
    else:
        try:
            articles = finnhub_news.fetch_company_news(ticker, days=7, limit=3)
            if articles:
                print(f"    OK - {len(articles)} articles")
                for article in articles:
                    print(f"      - [{article['published']}] {article['title'][:80]}")
            else:
                print("    EMPTY - key works but no articles in the window")
                print("            (expected for .NS/.BO symbols: free tier is US-only)")
        except Exception as exc:
            failures += 1
            print(f"    FAIL - {exc}")

    print("\n[2] fetch_news (Finnhub -> Yahoo fallback)")
    try:
        news = fetch_news(ticker)
        print(f"    {'OK' if news else 'EMPTY'} - {len(news)} articles"
              f"{' via ' + (news[0].get('source') or '?') if news else ''}")
    except Exception as exc:
        failures += 1
        print(f"    FAIL - {exc}")

    print("\n[3] Finnhub fundamentals")
    try:
        fundamentals = fetch_fundamentals(ticker)
        print(f"    {'OK' if fundamentals else 'EMPTY'} - {fundamentals or 'no metrics returned'}")
    except Exception as exc:
        failures += 1
        print(f"    FAIL - {exc}")

    print("\n[4] yfinance prices")
    try:
        prices = fetch_price_range(ticker, days=7)
        print(f"    {'OK' if prices else 'EMPTY'} - {len(prices or [])} rows")
    except Exception as exc:
        failures += 1
        print(f"    FAIL - {exc}")

    print("\n[5] Reddit sentiment")
    try:
        sentiment = fetch_reddit_sentiment(ticker)
        print(f"    OK - compound={sentiment.get('compound')} posts={sentiment.get('post_count')}")
    except Exception as exc:
        failures += 1
        print(f"    FAIL - {exc}")

    print(f"\n{'All checks passed.' if not failures else f'{failures} check(s) failed.'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "AAPL"))
