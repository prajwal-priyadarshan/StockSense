from datetime import date

from stocksense_data_access.belief_repo import BeliefRepository
from stocksense_data_access.postgres import PostgresPool

from .conftest import run


def test_the_newest_check_on_or_before_a_day_is_read_back(scratch_dsn: str) -> None:
    async def scenario() -> None:
        pool = PostgresPool(scratch_dsn)
        await pool.open()
        try:
            repo = BeliefRepository(pool)
            await repo.save_regime_check(date(2026, 12, 7), "calm", {1: ("a:weak",), 5: ()})
            await repo.save_regime_check(date(2026, 12, 8), "volatile", {1: ()})
            assert await repo.latest_regime_check(date(2026, 12, 7)) == {1: ("a:weak",), 5: ()}
            assert await repo.latest_regime_check() == {1: ()}
            assert await repo.latest_regime_check(date(2026, 1, 1)) == {}
            assert isinstance(await repo.resolved_beliefs(date(2026, 12, 8)), list)
        finally:
            await pool.close()

    run(scenario())
