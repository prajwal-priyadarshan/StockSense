"""Provider-neutral market-data interfaces (ADR-0012).

Both shapes deliberately match what `kiteconnect.KiteConnect` / the Kite `ConnectionManager`
already expose, so the paid Kite provider satisfies them unchanged and free providers (Angel One)
adapt *to* them rather than forcing a rewrite of the ingestor and Price Scout.

Canonical tick dict (one per tick, consumed by `stocksense_tick_ingest.normaliser`):
    instrument_token: int, last_price: float (rupees), volume_traded: int,
    exchange_timestamp: tz-aware datetime (optional; recv time is used when absent).

Canonical instrument row (consumed by `stocksense_price_scout.instruments`):
    instrument_token, tradingsymbol, exchange, segment, lot_size, tick_size (rupees), isin.

Canonical candle row (consumed by the backfill functions):
    date (tz-aware datetime), open, high, low, close, volume.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date, datetime
from typing import Any, Protocol


class TickFeed(Protocol):
    """A live tick stream. `start()` must not block; ticks arrive via `ticks()`."""

    @property
    def status(self) -> str:
        """`connected`, `degraded`, or `down`."""
        ...

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def subscribe(self, instrument_tokens: list[int]) -> None: ...

    def unsubscribe(self, instrument_tokens: list[int]) -> None: ...

    def ticks(self) -> AsyncIterator[list[dict[str, Any]]]: ...


class MarketDataClient(Protocol):
    """Blocking REST-style access to the instrument master and historical candles. Callers wrap
    these in `asyncio.to_thread`."""

    def instruments(self, exchange: str) -> list[dict[str, Any]]: ...

    def historical_data(
        self,
        instrument_token: int,
        from_date: date | datetime,
        to_date: date | datetime,
        interval: str,
    ) -> list[dict[str, Any]]:
        """`interval` is `minute` or `day`."""
        ...
