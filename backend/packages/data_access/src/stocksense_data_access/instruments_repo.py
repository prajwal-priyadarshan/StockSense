"""Instrument master repository (`market.instruments`) - PHASE-02 §6.2. Bitemporal: corrections
insert a new row rather than updating in place (ARCHITECTURE §3.3).
"""

from __future__ import annotations

from datetime import datetime

from stocksense_domain import Instrument, Symbol

from stocksense_data_access.bitemporal import BitemporalRepository
from stocksense_data_access.postgres import PostgresPool


class InstrumentsRepository(BitemporalRepository):
    def __init__(self, pool: PostgresPool) -> None:
        super().__init__(pool, table="market.instruments")

    async def upsert(self, instrument: Instrument, known_time: datetime) -> None:
        await self.insert_fact(
            {
                "instrument_token": instrument.instrument_token,
                "trading_symbol": instrument.trading_symbol.value,
                "exchange": instrument.exchange,
                "segment": instrument.segment,
                "lot_size": instrument.lot_size,
                "tick_size": instrument.tick_size,
                "isin": instrument.isin,
                "known_time": known_time,
            }
        )

    async def find_by_symbol(self, symbol: Symbol, as_of: datetime) -> Instrument | None:
        rows = await self.select_as_of(
            as_of, extra_where="trading_symbol = $1", extra_params=(symbol.value,)
        )
        if not rows:
            return None
        row = max(rows, key=lambda r: r["known_time"])  # latest known_time wins
        return Instrument(
            instrument_token=row["instrument_token"],
            trading_symbol=Symbol(row["trading_symbol"]),
            exchange=row["exchange"],
            segment=row["segment"],
            lot_size=row["lot_size"],
            tick_size=row["tick_size"],
            isin=row["isin"],
        )
