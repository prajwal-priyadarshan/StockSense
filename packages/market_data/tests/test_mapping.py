from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from stocksense_market_data.angelone.mapping import (
    candle_to_dict,
    format_angel_datetime,
    scrip_to_instrument_row,
    tick_to_canonical,
    to_angel_interval,
)

IST = timezone(timedelta(hours=5, minutes=30))

# Real rows copied from Angel One's public OpenAPIScripMaster.json.
RELIANCE = {
    "token": "2885",
    "symbol": "RELIANCE-EQ",
    "name": "RELIANCE",
    "expiry": "",
    "strike": "-1.000000",
    "lotsize": "1",
    "instrumenttype": "",
    "exch_seg": "NSE",
    "tick_size": "10.000000",
}
NIFTY_INDEX = {
    "token": "99926000",
    "symbol": "Nifty 50",
    "name": "NIFTY",
    "expiry": "",
    "strike": "0.000000",
    "lotsize": "1",
    "instrumenttype": "AMXIDX",
    "exch_seg": "NSE",
    "tick_size": "0.000000",
}


def _tick(**overrides: object) -> dict[str, object]:
    message: dict[str, object] = {
        "subscription_mode": 2,
        "exchange_type": 1,
        "token": "2885",
        "sequence_number": 7,
        "exchange_timestamp": 1_790_000_000_000,
        "last_traded_price": 291_550,
        "volume_trade_for_the_day": 1234,
    }
    message.update(overrides)
    return message


def test_tick_converts_paise_to_rupees_and_maps_fields() -> None:
    tick = tick_to_canonical(_tick())
    assert tick is not None
    assert tick["instrument_token"] == 2885
    assert tick["last_price"] == pytest.approx(2915.50)
    assert tick["volume_traded"] == 1234
    assert tick["exchange_timestamp"] == datetime.fromtimestamp(1_790_000_000, tz=UTC)


def test_tick_without_volume_or_timestamp_still_maps() -> None:
    tick = tick_to_canonical(_tick(volume_trade_for_the_day=None, exchange_timestamp=0))
    assert tick is not None
    assert tick["volume_traded"] == 0
    assert "exchange_timestamp" not in tick


@pytest.mark.parametrize(
    "overrides",
    [
        {"exchange_type": 3},  # BSE cash: tokens can collide with NSE
        {"exchange_type": 2},  # NSE F&O
        {"token": "not-a-number"},
        {"last_traded_price": 0},
        {"last_traded_price": None},
    ],
)
def test_tick_drops_unusable_messages(overrides: dict[str, object]) -> None:
    assert tick_to_canonical(_tick(**overrides)) is None


def test_tick_missing_token_is_dropped() -> None:
    message = _tick()
    del message["token"]
    assert tick_to_canonical(message) is None


def test_scrip_maps_nse_equity_to_canonical_instrument() -> None:
    assert scrip_to_instrument_row(RELIANCE) == {
        "instrument_token": 2885,
        "tradingsymbol": "RELIANCE",
        "exchange": "NSE",
        "segment": "NSE",
        "lot_size": 1,
        "tick_size": pytest.approx(0.10),
        "isin": None,
    }


def test_scrip_keeps_special_characters_in_trading_symbol() -> None:
    row = {**RELIANCE, "token": "2031", "symbol": "M&M-EQ", "name": "M&M"}
    mapped = scrip_to_instrument_row(row)
    assert mapped is not None
    assert mapped["tradingsymbol"] == "M&M"


@pytest.mark.parametrize(
    "row",
    [
        NIFTY_INDEX,
        {**RELIANCE, "exch_seg": "BSE"},
        {**RELIANCE, "symbol": "RELIANCE-BE"},
        {**RELIANCE, "instrumenttype": "OPTSTK"},
        {**RELIANCE, "lotsize": "abc"},
    ],
)
def test_scrip_skips_non_equity_and_malformed_rows(row: dict[str, str]) -> None:
    assert scrip_to_instrument_row(row) is None


def test_candle_parses_ist_offset_timestamp() -> None:
    candle = candle_to_dict(["2026-09-23T09:15:00+0530", 100, "101.5", 99, 100.5, 5000])
    assert candle["date"] == datetime(2026, 9, 23, 9, 15, tzinfo=IST)
    assert candle["date"].utcoffset() == timedelta(hours=5, minutes=30)
    assert (candle["open"], candle["high"], candle["low"], candle["close"]) == (
        100.0,
        101.5,
        99.0,
        100.5,
    )
    assert candle["volume"] == 5000


def test_interval_mapping_and_rejection() -> None:
    assert to_angel_interval("minute") == "ONE_MINUTE"
    assert to_angel_interval("day") == "ONE_DAY"
    with pytest.raises(ValueError, match="unsupported candle interval"):
        to_angel_interval("5minute")


def test_dates_expand_to_session_bounds_and_datetimes_pass_through() -> None:
    assert format_angel_datetime(date(2026, 9, 1), end_of_day=False) == "2026-09-01 09:15"
    assert format_angel_datetime(date(2026, 9, 30), end_of_day=True) == "2026-09-30 15:30"
    assert (
        format_angel_datetime(datetime(2026, 9, 1, 10, 5, 59), end_of_day=True)
        == "2026-09-01 10:05"
    )
