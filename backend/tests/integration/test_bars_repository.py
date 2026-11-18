"""BarsRepository against a real migrated database.

The unit tests use a fake connection, so they cannot notice that a table lacks the unique index
its `ON CONFLICT (symbol, bar_start)` needs. That is exactly how bars_1s went unchecked until the
first live tick (migration 0026); this test writes one bar per interval, twice, for real.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from stocksense_data_access import BarsRepository, PostgresPool
from stocksense_domain import Bar, Symbol

from tests.integration.conftest import _with_pool

START = datetime(2026, 11, 17, 4, 0, tzinfo=UTC)
STEP = {"1s": timedelta(seconds=1), "1m": timedelta(minutes=1), "1d": timedelta(days=1)}


@pytest.mark.parametrize("interval", ["1s", "1m", "1d"])
def test_writing_the_same_bar_twice_keeps_one_row(scratch_dsn: str, interval: str) -> None:
    bar = Bar(
        symbol=Symbol("INFY"),
        bar_start=START,
        bar_end=START + STEP[interval],
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=1_000,
        vwap=100.2,
        trades=10,
        is_final=True,
    )

    async def go(pool: PostgresPool) -> None:
        repo = BarsRepository(pool)
        await repo.write_bar(interval, bar)
        await repo.write_bar(interval, bar)  # a replay or a retried delivery
        rows = await repo.read_bars(interval, bar.symbol, START, START + timedelta(days=2))
        assert len(rows) == 1

    _with_pool(scratch_dsn, go)


def test_retention_and_compression_policies_exist_and_a_compressed_chunk_still_takes_writes(
    scratch_dsn: str,
) -> None:
    old = datetime(2026, 1, 5, 4, 0, tzinfo=UTC)  # far older than any retention window

    def bar(start: datetime, close: float) -> Bar:
        return Bar(
            symbol=Symbol("INFY"), bar_start=start, bar_end=start + timedelta(minutes=1),
            open=100.0, high=101.0, low=99.0, close=close, volume=10, vwap=100.0, trades=1,
            is_final=True,
        )  # fmt: skip

    async def go(pool: PostgresPool) -> None:
        async with pool.connection() as conn:
            jobs = {
                (r["hypertable_name"], r["proc_name"])
                for r in await conn.fetch(
                    "SELECT hypertable_name, proc_name FROM timescaledb_information.jobs "
                    "WHERE proc_name IN ('policy_retention', 'policy_compression')"
                )
            }
        assert ("bars_1s", "policy_retention") in jobs
        assert ("bars_1s", "policy_compression") in jobs
        assert ("bars_1m", "policy_compression") in jobs
        assert ("bars_1m", "policy_retention") not in jobs  # the history is kept

        repo = BarsRepository(pool)
        await repo.write_bar("1m", bar(old, 100.5))
        async with pool.connection() as conn:
            await conn.execute(
                "SELECT compress_chunk(c) FROM show_chunks('market.bars_1m', "
                "older_than => now() - interval '30 days') c"
            )
        await repo.write_bar("1m", bar(old, 100.5))  # a replayed duplicate into a compressed chunk
        await repo.write_bar("1m", bar(old + timedelta(minutes=1), 101.0))  # and a late new bar
        rows = await repo.read_bars("1m", Symbol("INFY"), old, old + timedelta(hours=1))
        assert [r.close for r in rows] == [100.5, 101.0]

    _with_pool(scratch_dsn, go)
