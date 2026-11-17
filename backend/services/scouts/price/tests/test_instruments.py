import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from stocksense_price_scout.instruments import parse_instrument, sync_instruments

RAW = {
    "instrument_token": 408065,
    "tradingsymbol": "INFY",
    "exchange": "NSE",
    "segment": "NSE",
    "lot_size": 1,
    "tick_size": 0.05,
    "isin": "INE009A01021",
}


def test_parse_instrument() -> None:
    instrument = parse_instrument(RAW)
    assert instrument.instrument_token == 408065
    assert instrument.trading_symbol.value == "INFY"
    assert instrument.isin == "INE009A01021"


def test_parse_instrument_without_isin() -> None:
    raw = {**RAW, "isin": ""}
    instrument = parse_instrument(raw)
    assert instrument.isin is None


def test_parse_instrument_missing_field_raises() -> None:
    raw = dict(RAW)
    del raw["lot_size"]
    with pytest.raises(KeyError):
        parse_instrument(raw)


def test_sync_instruments_upserts_each_parsed_row() -> None:
    async def run() -> None:
        kite = AsyncMock()
        kite.instruments = lambda exchange: [RAW, RAW]  # noqa: ARG005
        repo = AsyncMock()
        known_time = datetime(2026, 9, 23, tzinfo=UTC)

        count = await sync_instruments(kite, repo, known_time)

        assert count == 2
        assert repo.upsert.await_count == 2

    asyncio.run(run())


def test_sync_instruments_skips_malformed_rows() -> None:
    async def run() -> None:
        kite = AsyncMock()
        bad_row = {"instrument_token": "not-an-int"}
        kite.instruments = lambda exchange: [RAW, bad_row]  # noqa: ARG005
        repo = AsyncMock()

        count = await sync_instruments(kite, repo, datetime(2026, 9, 23, tzinfo=UTC))

        assert count == 1
        assert repo.upsert.await_count == 1

    asyncio.run(run())
