from datetime import UTC, datetime

from stocksense_tick_ingest.normaliser import normalise_tick

RECEIVED_AT = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_normalise_minimal_ltp_mode_tick() -> None:
    raw = {"instrument_token": 408065, "last_price": 1500.5}
    payload = normalise_tick(raw, RECEIVED_AT)

    assert payload.instrument_token == 408065
    assert payload.ltp == 1500.5
    assert payload.volume == 0
    assert payload.bid is None
    assert payload.ask is None
    assert payload.recv_ts == RECEIVED_AT
    assert payload.exchange_ts == RECEIVED_AT  # falls back to recv_ts when no exchange ts given


def test_normalise_quote_mode_tick_with_volume() -> None:
    raw = {"instrument_token": 408065, "last_price": 1500.5, "volume_traded": 12345}
    payload = normalise_tick(raw, RECEIVED_AT)
    assert payload.volume == 12345


def test_normalise_full_mode_tick_with_depth() -> None:
    raw = {
        "instrument_token": 408065,
        "last_price": 1500.5,
        "volume_traded": 100,
        "depth": {
            "buy": [{"price": 1500.0, "quantity": 10, "orders": 1}],
            "sell": [{"price": 1501.0, "quantity": 5, "orders": 1}],
        },
    }
    payload = normalise_tick(raw, RECEIVED_AT)
    assert payload.bid == 1500.0
    assert payload.ask == 1501.0


def test_normalise_uses_exchange_timestamp_when_present() -> None:
    exchange_ts = datetime(2026, 9, 23, 3, 59, 59, tzinfo=UTC)
    raw = {"instrument_token": 1, "last_price": 100.0, "exchange_timestamp": exchange_ts}
    payload = normalise_tick(raw, RECEIVED_AT)
    assert payload.exchange_ts == exchange_ts


def test_normalise_falls_back_to_volume_key_without_volume_traded() -> None:
    raw = {"instrument_token": 1, "last_price": 100.0, "volume": 42}
    payload = normalise_tick(raw, RECEIVED_AT)
    assert payload.volume == 42


def test_normalise_handles_empty_depth_levels() -> None:
    raw = {
        "instrument_token": 1,
        "last_price": 100.0,
        "depth": {"buy": [], "sell": []},
    }
    payload = normalise_tick(raw, RECEIVED_AT)
    assert payload.bid is None
    assert payload.ask is None
