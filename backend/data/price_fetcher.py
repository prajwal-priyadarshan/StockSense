from __future__ import annotations

import logging
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def fetch_price_history(ticker: str, period: str = "3mo", interval: str = "1d") -> pd.DataFrame | None:
    try:
        history = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
        if history is None or history.empty:
            return None
        history = history.reset_index()
        history = history[["Date", "Open", "High", "Low", "Close", "Volume"]]
        # Drop the NaN-filled row yfinance returns for an unsettled session -
        # it propagates NaN into current_price/RSI and then fails JSON encoding.
        history = history.dropna(subset=["Open", "High", "Low", "Close"])
        return history if not history.empty else None
    except Exception as exc:
        logger.exception("Failed to fetch price history for %s: %s", ticker, exc)
        return None


def fetch_price_range(ticker: str, days: int = 7) -> list[dict] | None:
    """Fetch daily OHLCV rows for the trailing `days` calendar days.

    Used by the /prices endpoint, which takes an arbitrary day count rather
    than one of yfinance's fixed `period` buckets.
    """
    try:
        end = datetime.utcnow()
        start = end - timedelta(days=max(days, 1) + 1)
        history = yf.Ticker(ticker).history(start=start, end=end, interval="1d", auto_adjust=False)
        if history is None or history.empty:
            return None
        history = history.reset_index()
        # yfinance emits a NaN-filled row for a session that has not settled
        # yet (and for stale holiday rows). json.dumps rejects NaN, so an
        # unfiltered row turned this endpoint into a 500.
        history = history.dropna(subset=["Open", "High", "Low", "Close"])
        rows: list[dict] = []
        for _, row in history.iterrows():
            volume = row["Volume"]
            rows.append(
                {
                    "date": row["Date"].isoformat(),
                    "open": round(float(row["Open"]), 2),
                    "high": round(float(row["High"]), 2),
                    "low": round(float(row["Low"]), 2),
                    "close": round(float(row["Close"]), 2),
                    "volume": int(volume) if pd.notna(volume) else 0,
                }
            )
        return rows or None
    except Exception as exc:
        logger.exception("Failed to fetch price range for %s: %s", ticker, exc)
        return None
