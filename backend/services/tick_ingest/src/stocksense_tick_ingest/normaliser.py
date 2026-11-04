"""Normalises a KiteTicker tick dict into a `TickPayload` (PHASE-02 §6.4.3).

Field names below follow pykiteconnect's documented tick dict shape (`KiteTicker.on_ticks`
callback, kite.trade/docs/connect/v3/websocket/). **Unverified against a live feed** in this
build — no broker account was available to confirm the exact keys/types against a real tick
dump. Re-check before depending on this in production; fields are read defensively (`.get()`
with fallbacks) rather than assumed present, since exact keys vary by subscription mode
(ltp/quote/full).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from stocksense_schemas import TickPayload


def normalise_tick(raw: dict[str, Any], received_at: datetime) -> TickPayload:
    instrument_token = int(raw["instrument_token"])
    ltp = float(raw["last_price"])
    volume = int(raw.get("volume_traded", raw.get("volume", 0)) or 0)

    bid: float | None = None
    ask: float | None = None
    depth = raw.get("depth")
    if isinstance(depth, dict):
        buy_levels = depth.get("buy") or []
        sell_levels = depth.get("sell") or []
        if buy_levels:
            bid = float(buy_levels[0]["price"])
        if sell_levels:
            ask = float(sell_levels[0]["price"])

    exchange_ts_raw = raw.get("exchange_timestamp") or raw.get("last_trade_time")
    exchange_ts = exchange_ts_raw if isinstance(exchange_ts_raw, datetime) else received_at

    return TickPayload(
        instrument_token=instrument_token,
        ltp=ltp,
        volume=volume,
        bid=bid,
        ask=ask,
        exchange_ts=exchange_ts,
        recv_ts=received_at,
    )
