"""StockSense data-access package: Postgres, bitemporal repositories, Redis, and object store."""

from stocksense_data_access.alerts_repo import AlertsRepository
from stocksense_data_access.bars_repo import BarsRepository
from stocksense_data_access.belief_hot_copy import BeliefHotCopy
from stocksense_data_access.belief_repo import BeliefRepository
from stocksense_data_access.bitemporal import BitemporalRepository, as_of_clause
from stocksense_data_access.conversations_repo import (
    AnalysisReportsRepository,
    ConversationsRepository,
    MessageRow,
)
from stocksense_data_access.documents_repo import (
    ChunkRow,
    DocumentRow,
    DocumentsRepository,
    SimilarChunk,
)
from stocksense_data_access.forecasts_repo import ForecastsRepository, NewForecast, StoredForecast
from stocksense_data_access.instruments_repo import InstrumentsRepository
from stocksense_data_access.live_state import LiveStateStore
from stocksense_data_access.objectstore import ObjectStoreClient
from stocksense_data_access.postgres import PostgresPool
from stocksense_data_access.redis import RedisClient
from stocksense_data_access.trading_repo import MarketSnapshot, TradingRepository
from stocksense_data_access.universes_repo import UniversesRepository
from stocksense_data_access.watchlist_repo import WatchlistRepository

__version__ = "0.1.0"

__all__ = [
    "BarsRepository",
    "AlertsRepository",
    "AnalysisReportsRepository",
    "BeliefHotCopy",
    "BeliefRepository",
    "ChunkRow",
    "ConversationsRepository",
    "DocumentRow",
    "DocumentsRepository",
    "MessageRow",
    "SimilarChunk",
    "ForecastsRepository",
    "NewForecast",
    "StoredForecast",
    "BitemporalRepository",
    "InstrumentsRepository",
    "LiveStateStore",
    "ObjectStoreClient",
    "MarketSnapshot",
    "PostgresPool",
    "TradingRepository",
    "RedisClient",
    "UniversesRepository",
    "WatchlistRepository",
    "as_of_clause",
]
