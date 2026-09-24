"""Angel One SmartAPI adapter (free market data) - ADR-0012."""

from stocksense_market_data.angelone.client import AngelOneClient, AngelOneError
from stocksense_market_data.angelone.feed import AngelOneFeed
from stocksense_market_data.angelone.session import (
    AngelOneAuthError,
    AngelOneCredentials,
    AngelOneSession,
    login,
)

__all__ = [
    "AngelOneAuthError",
    "AngelOneClient",
    "AngelOneCredentials",
    "AngelOneError",
    "AngelOneFeed",
    "AngelOneSession",
    "login",
]
