import pytest
from stocksense_domain import Instrument, Symbol


def _instrument(**overrides: object) -> Instrument:
    defaults: dict[str, object] = {
        "instrument_token": 408065,
        "trading_symbol": Symbol("INFY"),
        "exchange": "NSE",
        "segment": "NSE",
        "lot_size": 1,
        "tick_size": 0.05,
    }
    defaults.update(overrides)
    return Instrument(**defaults)  # type: ignore[arg-type]


def test_valid_instrument_constructs() -> None:
    instrument = _instrument()
    assert instrument.trading_symbol.value == "INFY"
    assert instrument.isin is None


def test_non_positive_instrument_token_rejected() -> None:
    with pytest.raises(ValueError, match="instrument_token must be positive"):
        _instrument(instrument_token=0)


def test_non_positive_lot_size_rejected() -> None:
    with pytest.raises(ValueError, match="lot_size must be positive"):
        _instrument(lot_size=0)


def test_non_positive_tick_size_rejected() -> None:
    with pytest.raises(ValueError, match="tick_size must be positive"):
        _instrument(tick_size=0)
