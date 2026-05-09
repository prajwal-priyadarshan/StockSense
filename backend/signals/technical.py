from __future__ import annotations

import pandas as pd


def compute_rsi(close: pd.Series, period: int = 14) -> float | None:
    if len(close) < period + 1:
        return None
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    rsi = 100 - (100 / (1 + rs))
    latest = rsi.iloc[-1]
    return None if pd.isna(latest) else float(latest)


def compute_macd_signal(close: pd.Series) -> float | None:
    if len(close) < 35:
        return None
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    histogram = macd - signal
    latest = histogram.iloc[-1]
    return None if pd.isna(latest) else float(latest)


def compute_bb_position(close: pd.Series, period: int = 20) -> float | None:
    if len(close) < period:
        return None
    rolling = close.rolling(period)
    middle = rolling.mean()
    std = rolling.std()
    upper = middle + (2 * std)
    lower = middle - (2 * std)
    latest_close = close.iloc[-1]
    latest_upper = upper.iloc[-1]
    latest_lower = lower.iloc[-1]
    if pd.isna(latest_upper) or pd.isna(latest_lower) or latest_upper == latest_lower:
        return None
    return float((latest_close - latest_lower) / (latest_upper - latest_lower))
