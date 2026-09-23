import pytest
from stocksense_domain import Symbol, Universe, UniverseTier


def test_valid_universe_constructs() -> None:
    universe = Universe(
        name="nifty50",
        tier=UniverseTier.T2_NIFTY50,
        symbols=(Symbol("INFY"), Symbol("TCS")),
        version=1,
    )
    assert len(universe.symbols) == 2


def test_empty_symbols_rejected() -> None:
    with pytest.raises(ValueError, match="at least one symbol"):
        Universe(name="empty", tier=UniverseTier.T1_WATCHLIST, symbols=(), version=1)


def test_duplicate_symbols_rejected() -> None:
    with pytest.raises(ValueError, match="must be unique"):
        Universe(
            name="dup",
            tier=UniverseTier.T1_WATCHLIST,
            symbols=(Symbol("INFY"), Symbol("INFY")),
            version=1,
        )


def test_version_must_be_positive() -> None:
    with pytest.raises(ValueError, match="version must be >= 1"):
        Universe(name="v0", tier=UniverseTier.T1_WATCHLIST, symbols=(Symbol("INFY"),), version=0)
