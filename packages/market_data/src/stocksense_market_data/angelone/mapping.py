"""Pure mappings from Angel One SmartAPI payloads to StockSense's canonical market-data shapes
(see `stocksense_market_data.protocols`).

Field names come from the official `smartapi-python` SDK source
(`SmartWebSocketV2._parse_binary_data`, `SmartConnect.getCandleData`) and the public
`OpenAPIScripMaster.json`, both read directly while writing this. **Not yet confirmed against a
live Angel One session** — no account credentials were available; the paise scaling of streamed
prices in particular follows Angel's documentation and should be checked against a real tick
once a session is available.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

NSE_CM_EXCHANGE_TYPE = 1
PAISE_PER_RUPEE = 100
EQUITY_SERIES_SUFFIX = "-EQ"

_INTERVALS = {"minute": "ONE_MINUTE", "day": "ONE_DAY"}


def tick_to_canonical(message: Mapping[str, Any]) -> dict[str, Any] | None:
    """Map one parsed WebSocket message to the canonical tick dict.

    Returns None for anything that is not a usable NSE cash-segment price tick. Tokens are only
    unique within an exchange segment, so other segments are dropped rather than risk mapping a
    BSE/F&O token onto an NSE instrument.
    """
    if message.get("exchange_type") != NSE_CM_EXCHANGE_TYPE:
        return None
    try:
        token = int(message["token"])
        ltp_paise = int(message["last_traded_price"])
    except (KeyError, TypeError, ValueError):
        return None
    if ltp_paise <= 0:
        return None

    tick: dict[str, Any] = {
        "instrument_token": token,
        "last_price": ltp_paise / PAISE_PER_RUPEE,
        "volume_traded": int(message.get("volume_trade_for_the_day") or 0),
    }
    exchange_ms = message.get("exchange_timestamp")
    if isinstance(exchange_ms, int) and exchange_ms > 0:
        tick["exchange_timestamp"] = datetime.fromtimestamp(exchange_ms / 1000, tz=UTC)
    return tick


def scrip_to_instrument_row(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """Map one `OpenAPIScripMaster.json` entry to the canonical instrument row.

    Only NSE cash equities in the `-EQ` series qualify (v1 universe is NSE Nifty 50, ADR-0009).
    Angel quotes `tick_size` in paise and does not publish ISINs.
    """
    symbol = str(row.get("symbol", ""))
    if row.get("exch_seg") != "NSE" or row.get("instrumenttype") != "":
        return None
    if not symbol.endswith(EQUITY_SERIES_SUFFIX):
        return None
    try:
        return {
            "instrument_token": int(row["token"]),
            "tradingsymbol": symbol.removesuffix(EQUITY_SERIES_SUFFIX),
            "exchange": "NSE",
            "segment": "NSE",
            "lot_size": int(row["lotsize"]),
            "tick_size": float(row["tick_size"]) / PAISE_PER_RUPEE,
            "isin": None,
        }
    except (KeyError, TypeError, ValueError):
        return None


def candle_to_dict(candle: list[Any]) -> dict[str, Any]:
    """`[timestamp, open, high, low, close, volume]` -> canonical candle row."""
    timestamp, open_, high, low, close, volume = candle
    return {
        "date": datetime.strptime(str(timestamp), "%Y-%m-%dT%H:%M:%S%z"),
        "open": float(open_),
        "high": float(high),
        "low": float(low),
        "close": float(close),
        "volume": int(volume),
    }


def to_angel_interval(interval: str) -> str:
    try:
        return _INTERVALS[interval]
    except KeyError:
        raise ValueError(
            f"unsupported candle interval {interval!r}; expected minute or day"
        ) from None


def format_angel_datetime(value: date | datetime, *, end_of_day: bool) -> str:
    """Angel's `fromdate`/`todate` are IST-local `YYYY-MM-DD HH:MM`. A bare `date` expands to the
    NSE session bounds (09:15 open / 15:30 close) so a date range covers whole sessions."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return f"{value:%Y-%m-%d} {'15:30' if end_of_day else '09:15'}"
