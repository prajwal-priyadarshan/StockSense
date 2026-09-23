"""Restore rolling feature state from TimescaleDB after a restart (PHASE-02 §6.5.6) — so a
restarted stream engine doesn't have to wait for its windows to refill from live ticks alone.
"""

from __future__ import annotations

from datetime import datetime

from stocksense_data_access import BarsRepository
from stocksense_domain import Symbol

from stocksense_stream_engine.features.realized_vol import RealizedVolatility
from stocksense_stream_engine.features.returns import log_return


async def restore_realized_vol(
    bars_repo: BarsRepository,
    symbol: Symbol,
    interval: str,
    window: int,
    lookback_start: datetime,
    as_of: datetime,
) -> RealizedVolatility:
    """Rebuild a `RealizedVolatility` window from the most recent `window + 1` bars in
    TimescaleDB."""
    bars = await bars_repo.read_bars(interval, symbol, lookback_start, as_of)
    vol = RealizedVolatility(window)
    closes = [bar.close for bar in bars[-(window + 1) :]]
    for previous_close, current_close in zip(closes, closes[1:], strict=False):
        vol.update(log_return(current_close, previous_close))
    return vol
