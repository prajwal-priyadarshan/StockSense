"""StockSense market-data package: provider-neutral interfaces and the free Angel One adapter."""

from stocksense_market_data.protocols import MarketDataClient, TickFeed

__version__ = "0.1.0"

__all__ = ["MarketDataClient", "TickFeed"]
