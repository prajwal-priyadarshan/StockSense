from __future__ import annotations

import logging

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def fetch_price_history(ticker: str, period: str = "3mo", interval: str = "1d") -> pd.DataFrame | None:
    try:
        history = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
        if history is None or history.empty:
            return None
        history = history.reset_index()
        return history[["Date", "Open", "High", "Low", "Close", "Volume"]]
    except Exception as exc:
        logger.exception("Failed to fetch price history for %s: %s", ticker, exc)
        return None
