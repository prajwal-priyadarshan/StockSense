"""A query that reaches a class T table without a tenant context fails closed, and is counted so
that an alert can fire (REMAINING-WORK A-57)."""

from __future__ import annotations

from datetime import UTC, datetime

import asyncpg
import pytest
from stocksense_data_access import PostgresPool, WatchlistRepository
from stocksense_observability.metrics import REGISTRY

from tests.integration.conftest import TENANT_A, USER, _ctx, _with_pool

METRIC = "stocksense_tenant_context_missing_total"
QUERY = "SELECT count(*) FROM app.watchlists"


def _count() -> float:
    return REGISTRY.get_sample_value(METRIC) or 0.0


def test_a_query_without_a_tenant_context_is_counted(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        before = _count()
        with pytest.raises(asyncpg.PostgresError):
            async with pool.connection() as conn:
                await conn.fetchval(QUERY)
        with pytest.raises(asyncpg.PostgresError):
            async with pool.transaction() as conn:
                await conn.fetchval(QUERY)
        assert _count() == before + 2

    _with_pool(tenants, go)


def test_ordinary_use_and_unrelated_errors_are_not_counted(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        before = _count()
        await WatchlistRepository(pool).current(_ctx(TENANT_A), USER, datetime.now(UTC))
        with pytest.raises(asyncpg.PostgresError):
            async with pool.connection() as conn:
                await conn.fetchval("SELECT * FROM no_such_table")
        assert _count() == before

    _with_pool(tenants, go)
