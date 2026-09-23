"""StockSense data-access package: Postgres, bitemporal repositories, Redis, and object store."""

from stocksense_data_access.bitemporal import BitemporalRepository, as_of_clause
from stocksense_data_access.objectstore import ObjectStoreClient
from stocksense_data_access.postgres import PostgresPool
from stocksense_data_access.redis import RedisClient

__version__ = "0.1.0"

__all__ = [
    "BitemporalRepository",
    "ObjectStoreClient",
    "PostgresPool",
    "RedisClient",
    "as_of_clause",
]
