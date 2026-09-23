"""Instrument master value type (PHASE-02 §6.2)."""

from __future__ import annotations

from dataclasses import dataclass

from stocksense_domain.types import Symbol


@dataclass(frozen=True, slots=True)
class Instrument:
    """One row of the broker's instrument master: maps a tradable instrument to its identifiers."""

    instrument_token: int
    trading_symbol: Symbol
    exchange: str
    segment: str
    lot_size: int
    tick_size: float
    isin: str | None = None

    def __post_init__(self) -> None:
        if self.instrument_token <= 0:
            raise ValueError("instrument_token must be positive")
        if self.lot_size <= 0:
            raise ValueError("lot_size must be positive")
        if self.tick_size <= 0:
            raise ValueError("tick_size must be positive")
