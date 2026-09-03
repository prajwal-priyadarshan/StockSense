from __future__ import annotations

import logging
from dataclasses import dataclass

from data import nse_client

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryRow:
    symbol: str  # bare NSE trading symbol, no ".NS" suffix yet
    source_key: str
    signal_type: str  # TOP_GAINER | TOP_LOSER | 52W_HIGH | 52W_LOW | MOST_ACTIVE
    rank: int | None
    value: float | None


def _normalize_symbol(row: dict) -> str | None:
    symbol = row.get("symbol") or row.get("symbol_x") or row.get("symbolCode")
    if not symbol or not isinstance(symbol, str):
        return None
    return symbol.strip().upper()


def _to_float(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _rows_to_signals(rows: list[dict], signal_type: str, source_key: str, value_keys: tuple[str, ...]) -> list[DiscoveryRow]:
    signals: list[DiscoveryRow] = []
    for rank, row in enumerate(rows, start=1):
        symbol = _normalize_symbol(row)
        if not symbol:
            continue
        value = None
        for key in value_keys:
            value = _to_float(row.get(key))
            if value is not None:
                break
        signals.append(DiscoveryRow(symbol=symbol, source_key=source_key, signal_type=signal_type, rank=rank, value=value))
    return signals


def fetch_nse_top_movers(limit: int = 20) -> list[DiscoveryRow]:
    """Most-active, top gainers/losers, and 52-week high/low straight from
    NSE's own JSON APIs - the same ones nseindia.com's own screens call.

    Each leg is independent: one endpoint failing doesn't stop the others.
    Raises `nse_client.NSEFetchError` only if every leg fails; callers should
    still wrap this and skip on error, matching the plan's "never let a
    discovery-scrape failure interrupt the core pipeline" rule.
    """
    legs = (
        ("MOST_ACTIVE", lambda: nse_client.fetch_most_active(limit=limit), ("totalTradedValue", "tradedValue", "totalTradedVolume")),
        ("TOP_GAINER", lambda: nse_client.fetch_variations("gainers", limit=limit), ("perChange", "pChange", "netPrice")),
        ("TOP_LOSER", lambda: nse_client.fetch_variations("loosers", limit=limit), ("perChange", "pChange", "netPrice")),
        ("52W_HIGH", lambda: nse_client.fetch_52week("high", limit=limit), ("new52WHigh", "lastPrice")),
        ("52W_LOW", lambda: nse_client.fetch_52week("low", limit=limit), ("new52WLow", "lastPrice")),
    )

    signals: list[DiscoveryRow] = []
    failures = 0
    for signal_type, fetch, value_keys in legs:
        try:
            rows = fetch()
        except nse_client.NSEFetchError as exc:
            failures += 1
            logger.warning("NSE discovery leg %s failed: %s", signal_type, exc)
            continue
        signals += _rows_to_signals(rows, signal_type, "nse_top_movers", value_keys)

    if failures == len(legs):
        raise nse_client.NSEFetchError("all NSE discovery legs failed")

    return signals
