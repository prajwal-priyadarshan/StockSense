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
