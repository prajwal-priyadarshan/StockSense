import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from stocksense_data_access.postgres import PostgresPool


def test_raw_raises_before_open() -> None:
    pool = PostgresPool("postgresql://localhost/test")
    with pytest.raises(RuntimeError, match="not open"):
        _ = pool.raw


def test_open_creates_pool_once_and_close_tears_down() -> None:
    async def run() -> None:
        fake_pool = MagicMock()
        fake_pool.close = AsyncMock()

        with patch(
            "stocksense_data_access.postgres.asyncpg.create_pool",
            new=AsyncMock(return_value=fake_pool),
        ) as create_pool:
            pool = PostgresPool("postgresql://localhost/test", min_size=2, max_size=5)
            await pool.open()
            await pool.open()  # second call must not create a second pool
            create_pool.assert_awaited_once_with(
                "postgresql://localhost/test", min_size=2, max_size=5
            )
            assert pool.raw is fake_pool

            await pool.close()
            fake_pool.close.assert_awaited_once()
            with pytest.raises(RuntimeError, match="not open"):
                _ = pool.raw

    asyncio.run(run())


def test_connection_and_transaction_acquire_from_pool() -> None:
    async def run() -> None:
        fake_conn = AsyncMock()

        @asynccontextmanager
        async def fake_acquire():  # noqa: ANN202
            yield fake_conn

        fake_pool = MagicMock()
        fake_pool.acquire = fake_acquire

        with patch(
            "stocksense_data_access.postgres.asyncpg.create_pool",
            new=AsyncMock(return_value=fake_pool),
        ):
            pool = PostgresPool("postgresql://localhost/test")
            await pool.open()

            async with pool.connection() as conn:
                assert conn is fake_conn

            fake_conn.transaction = MagicMock(return_value=_noop_ctx())
            async with pool.transaction() as conn:
                assert conn is fake_conn

    asyncio.run(run())


@asynccontextmanager
async def _noop_ctx():  # noqa: ANN202
    yield None


def test_ping_executes_select_1() -> None:
    async def run() -> None:
        fake_conn = AsyncMock()

        @asynccontextmanager
        async def fake_acquire():  # noqa: ANN202
            yield fake_conn

        fake_pool = MagicMock()
        fake_pool.acquire = fake_acquire

        with patch(
            "stocksense_data_access.postgres.asyncpg.create_pool",
            new=AsyncMock(return_value=fake_pool),
        ):
            pool = PostgresPool("postgresql://localhost/test")
            await pool.open()
            await pool.ping()
            fake_conn.execute.assert_awaited_once_with("SELECT 1")

    asyncio.run(run())
