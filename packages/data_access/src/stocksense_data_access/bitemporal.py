"""Bitemporal repository helpers (ARCHITECTURE §3.3, TRD §8.2).

Every fact table carries `valid_time` (when true in the world) and `known_time` (when StockSense
learned it). Queries filter `known_time <= as_of`; corrections are new rows, facts are never
UPDATEd or DELETEd.

JSON/JSONB columns: asyncpg negotiates each parameter's type with Postgres from the query itself,
and its default jsonb codec expects a `str`, not a raw `dict`/`list` — callers must pass an
already-serialized JSON string (`json.dumps(...)` or `model_dump_json()`) for those columns.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from asyncpg import Record

from stocksense_data_access.postgres import PostgresPool


def as_of_clause(column: str, param_index: int) -> str:
    """A `WHERE`-ready `known_time <= $n` fragment; bind `as_of` at `param_index`."""
    return f"{column} <= ${param_index}"


class BitemporalRepository:
    """Base class for repositories over an append-only, bitemporal fact table."""

    def __init__(
        self, pool: PostgresPool, table: str, known_time_column: str = "known_time"
    ) -> None:
        self._pool = pool
        self._table = table
        self._known_time_column = known_time_column

    async def insert_fact(self, columns: dict[str, Any], *, on_conflict: str | None = None) -> None:
        """Insert a fact row. Facts are insert-only — corrections are new rows, never UPDATEs.

        `on_conflict`, if given, is appended verbatim after `INSERT ... VALUES (...)`, e.g.
        `"ON CONFLICT (event_id, known_time) DO NOTHING"` — needed because a consumer's Redis
        idempotency check (packages/events `IdempotencyGuard`) is TTL-bounded, not a durable
        guarantee; a redelivered event must not turn into a duplicate row or a spurious failure.
        """
        names = list(columns.keys())
        placeholders = ", ".join(f"${i}" for i in range(1, len(names) + 1))
        column_list = ", ".join(names)
        query = f"INSERT INTO {self._table} ({column_list}) VALUES ({placeholders})"  # noqa: S608
        if on_conflict is not None:
            query = f"{query} {on_conflict}"
        async with self._pool.connection() as conn:
            await conn.execute(query, *columns.values())

    async def select_as_of(
        self, as_of: datetime, extra_where: str | None = None, extra_params: tuple[Any, ...] = ()
    ) -> list[Record]:
        """`SELECT * FROM {table} WHERE known_time <= as_of [AND extra_where]`.

        `extra_where` (if given) must use placeholders `$1..$len(extra_params)`, matching the
        positional order of `extra_params`; `as_of` is always bound at the next placeholder.
        """
        as_of_index = len(extra_params) + 1
        clause = as_of_clause(self._known_time_column, as_of_index)
        where = f"WHERE {clause}" if extra_where is None else f"WHERE {clause} AND {extra_where}"
        query = f"SELECT * FROM {self._table} {where}"  # noqa: S608
        async with self._pool.connection() as conn:
            return list(await conn.fetch(query, *extra_params, as_of))
