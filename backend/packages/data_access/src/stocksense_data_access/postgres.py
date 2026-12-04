"""Async PostgreSQL connection pool and transaction helper (PHASE-01 §6.7.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from stocksense_observability.metrics import counter

TENANT_CONTEXT_MISSING = counter(
    "tenant_context_missing_total",
    "Queries on tenant tables that ran without a tenant context. Row-level security refused them; "
    "any value above zero is a code path that forgot with_tenant.",
)


def _is_missing_tenant_context(exc: asyncpg.PostgresError) -> bool:
    """A fresh connection has no `app.tenant_id` at all; a reused one has it as an empty string."""
    message = str(exc)
    if isinstance(exc, asyncpg.UndefinedObjectError):
        return "app.tenant_id" in message
    return isinstance(exc, asyncpg.InvalidTextRepresentationError) and 'uuid: ""' in message


@asynccontextmanager
async def _counting_missing_context() -> AsyncIterator[None]:
    try:
        yield
    except asyncpg.PostgresError as exc:
        if _is_missing_tenant_context(exc):
            TENANT_CONTEXT_MISSING.inc()
        raise


class PostgresPool:
    """Owns a single asyncpg pool; every repository acquires connections through it."""

    def __init__(self, dsn: str, *, min_size: int = 1, max_size: int = 10) -> None:
        self._dsn = dsn
        self._min_size = min_size
        self._max_size = max_size
        self._pool: asyncpg.Pool | None = None

    async def open(self) -> None:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                self._dsn, min_size=self._min_size, max_size=self._max_size
            )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @property
    def raw(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("PostgresPool is not open; call open() first")
        return self._pool

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[asyncpg.pool.PoolConnectionProxy]:
        async with _counting_missing_context(), self.raw.acquire() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[asyncpg.pool.PoolConnectionProxy]:
        async with _counting_missing_context(), self.raw.acquire() as conn, conn.transaction():
            yield conn

    async def ping(self) -> None:
        async with self.connection() as conn:
            await conn.execute("SELECT 1")
