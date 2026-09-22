from __future__ import annotations

import logging

import requests

from config import settings

logger = logging.getLogger(__name__)


def fetch_fundamentals(ticker: str) -> dict:
    if not settings.FINNHUB_API_KEY:
        return {}

    try:
        url = f"https://finnhub.io/api/v1/stock/metric?symbol={ticker}&metric=all&token={settings.FINNHUB_API_KEY}"
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        payload = response.json()
        metric = payload.get("metric", {})
        return {
            "peRatio": metric.get("peNormalizedAnnual"),
            "epsAnnual": metric.get("epsNormalizedAnnual"),
            "52WeekHigh": metric.get("52WeekHigh"),
            "52WeekLow": metric.get("52WeekLow"),
            "revenueGrowthTTMYoy": metric.get("revenueGrowthTTMYoy"),
        }
    except Exception as exc:
        logger.exception("Failed to fetch fundamentals for %s: %s", ticker, exc)
        return {}
