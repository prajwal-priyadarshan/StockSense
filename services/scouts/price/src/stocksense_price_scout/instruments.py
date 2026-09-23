"""Instrument master sync (PHASE-02 §6.2): downloads the broker's instrument dump and stores it
bitemporally.

**Unverified against a live account** in this build — the shape below matches Kite Connect's
documented `instruments()` REST response
(kite.trade/docs/connect/v3/market-quotes/#instruments-api), but this has never actually run.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from kiteconnect import KiteConnect
from stocksense_data_access import InstrumentsRepository
from stocksense_domain import Instrument, Symbol


def parse_instrument(raw: dict[str, Any]) -> Instrument:
    return Instrument(
        instrument_token=int(raw["instrument_token"]),
        trading_symbol=Symbol(str(raw["tradingsymbol"])),
        exchange=str(raw["exchange"]),
        segment=str(raw["segment"]),
        lot_size=int(raw["lot_size"]),
        tick_size=float(raw["tick_size"]),
        isin=(str(raw["isin"]) if raw.get("isin") else None),
    )


async def sync_instruments(
    kite: KiteConnect, repo: InstrumentsRepository, known_time: datetime, exchange: str = "NSE"
) -> int:
    """Fetch and upsert the instrument master for `exchange`; returns how many were stored.

    Malformed rows (missing/unparsable fields — some instrument dump rows are derivatives with a
    different shape) are skipped rather than aborting the whole sync.
    """
    raw_instruments = await asyncio.to_thread(kite.instruments, exchange)
    count = 0
    for raw in raw_instruments:
        try:
            instrument = parse_instrument(raw)
        except (KeyError, ValueError, TypeError):
            continue
        await repo.upsert(instrument, known_time)
        count += 1
    return count
