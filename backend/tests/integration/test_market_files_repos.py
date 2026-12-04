from datetime import UTC, date, datetime

from stocksense_data_access.financials_repo import FinancialsRepository, StoredResult
from stocksense_data_access.flows_repo import (
    FlowsRepository,
    StoredDeal,
    StoredInstitutional,
    latest_run,
)
from stocksense_data_access.postgres import PostgresPool

from .conftest import run

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


def _result(published: date, revenue: float) -> StoredResult:
    return StoredResult(
        "FINTEST", date(2026, 9, 30), "consolidated", published, revenue, 10.0, None, None,
        "file", None,
    )  # fmt: skip


def test_results_are_read_by_publication_date_and_a_second_import_corrects(
    scratch_dsn: str,
) -> None:
    async def scenario() -> None:
        pool = PostgresPool(scratch_dsn)
        await pool.open()
        try:
            repo = FinancialsRepository(pool)
            await repo.save([_result(date(2026, 10, 15), 100.0)], NOW)
            await repo.save(
                [_result(date(2026, 10, 15), 110.0), _result(date(2026, 11, 20), 90.0)], NOW
            )
            early = await repo.published_between(date(2026, 1, 1), date(2026, 11, 1), "FINTEST")
            assert [r.revenue for r in early] == [110.0]
            later = await repo.published_between(date(2026, 1, 1), date(2026, 12, 1), "FINTEST")
            assert [r.revenue for r in later] == [110.0, 90.0]
        finally:
            await pool.close()

    run(scenario())


def test_deals_are_stored_once_and_coverage_is_what_every_kind_covers(scratch_dsn: str) -> None:
    async def scenario() -> None:
        pool = PostgresPool(scratch_dsn)
        await pool.open()
        try:
            repo = FlowsRepository(pool)
            assert await repo.coverage(date(2026, 12, 4)) is None
            deal = StoredDeal("FLOWTEST", date(2026, 11, 3), "bulk", "A", "buy", 100.0, 5.0)
            for _ in range(2):
                await repo.save_deals("bulk", [deal], date(2026, 11, 1), date(2026, 11, 10), NOW)
            await repo.save_deals("bulk", [], date(2026, 11, 12), date(2026, 12, 3), NOW)
            await repo.save_deals("block", [], date(2026, 11, 20), date(2026, 11, 30), NOW)
            assert await repo.deals_between(date(2026, 11, 1), date(2026, 12, 4)) == [deal]
            assert await repo.coverage(date(2026, 12, 4)) == (
                date(2026, 11, 20),
                date(2026, 11, 30),
            )
            # As of an earlier day, nothing imported for later days is counted.
            assert await repo.coverage(date(2026, 11, 5)) == (date(2026, 11, 1), date(2026, 11, 5))
            figure = StoredInstitutional(date(2026, 12, 3), "fii", -5.0)
            await repo.save_institutional([figure], NOW)
            assert await repo.institutional_between(date(2026, 12, 1), date(2026, 12, 4)) == [
                figure
            ]
        finally:
            await pool.close()

    run(scenario())


def test_a_gap_longer_than_a_long_weekend_breaks_a_stretch() -> None:
    assert latest_run(
        [(date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 3, 1), date(2026, 3, 5))]
    ) == (date(2026, 3, 1), date(2026, 3, 5))
    assert latest_run([]) is None
