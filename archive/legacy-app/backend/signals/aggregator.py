from __future__ import annotations

import math

import pandas as pd

from data.fundamentals_fetcher import fetch_fundamentals
from data.news_fetcher import fetch_news
from data.price_fetcher import fetch_price_history
from data.sentiment_fetcher import fetch_reddit_sentiment
from signals.technical import compute_bb_position, compute_macd_signal, compute_rsi


def _clean(value):
    """NaN/inf -> None, recursively.

    Technical indicators return NaN on short histories and json.dumps refuses
    to encode it, which surfaced as a 500 from /stocks/analyze.
    """
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def build_signal_context(ticker: str) -> dict:
    price_data = fetch_price_history(ticker)
    if price_data is None or price_data.empty:
        return {"ticker": ticker, "error": "price history unavailable"}

    df = pd.DataFrame(price_data)
    close = df["Close"]
    volume = df["Volume"]
    latest = df.iloc[-1]

    news = fetch_news(ticker)
    sentiment = fetch_reddit_sentiment(ticker)
    fundamentals = fetch_fundamentals(ticker)

    volume_mean = volume.tail(20).mean() if len(volume) >= 20 else volume.mean()
    volume_ratio = float(latest["Volume"] / volume_mean) if volume_mean else None
    prev_close = close.iloc[-6] if len(close) >= 6 else close.iloc[0]
    price_change_5d_pct = float(((latest["Close"] / prev_close) - 1) * 100) if prev_close else None

    return _clean({
        "ticker": ticker,
        "current_price": float(latest["Close"]),
        "price_change_5d_pct": price_change_5d_pct,
        "rsi_14": compute_rsi(close),
        "macd_histogram": compute_macd_signal(close),
        "bb_position": compute_bb_position(close),
        "volume_ratio": volume_ratio,
        "recent_news": [item["title"] for item in news],
        "news_count": len(news),
        "reddit_sentiment": sentiment.get("compound", 0.0),
        "reddit_post_count": sentiment.get("post_count", 0),
        "sample_reddit_titles": sentiment.get("sample_titles", []),
        "pe_ratio": fundamentals.get("peRatio"),
        "eps_annual": fundamentals.get("epsAnnual"),
        "revenue_growth_yoy": fundamentals.get("revenueGrowthTTMYoy"),
        "52w_high": fundamentals.get("52WeekHigh"),
        "52w_low": fundamentals.get("52WeekLow"),
        "news_articles": news,
    })
