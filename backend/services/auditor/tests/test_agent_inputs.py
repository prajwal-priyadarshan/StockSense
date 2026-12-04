"""What the daily and on-demand runs hand the agents from imported files."""

import asyncio
from datetime import date, timedelta

from stocksense_auditor.agents_job import financial_results, flow_data
from stocksense_data_access.financials_repo import StoredResult
from stocksense_data_access.flows_repo import StoredDeal, StoredInstitutional

DAY = date(2026, 12, 4)
run = asyncio.run


class _Results:
    async def published_between(self, first, last, symbol=None):  # type: ignore[no-untyped-def]
        assert last == DAY and first < DAY - timedelta(days=700) and symbol == "INFY"
        return [
            StoredResult(
                "INFY",
                date(2026, 9, 30),
                "consolidated",
                date(2026, 10, 15),
                1.0,
                2.0,
                None,
                None,
                "file",
                None,
            )  # fmt: skip
        ]


class _Flows:
    def __init__(self, covered: tuple[date, date] | None) -> None:
        self.covered = covered

    async def coverage(self, as_of: date):  # type: ignore[no-untyped-def]
        return self.covered

    async def deals_between(self, first, last, symbol=None):  # type: ignore[no-untyped-def]
        assert last == DAY
        return [StoredDeal("INFY", DAY, "bulk", "A", "buy", 10.0, 5.0)]

    async def institutional_between(self, first, last):  # type: ignore[no-untyped-def]
        return [StoredInstitutional(DAY, "fii", -3.0)]


def test_stored_results_become_what_the_fundamental_agent_reads() -> None:
    (result,) = run(financial_results(_Results(), DAY, "INFY"))
    assert (result.symbol, result.published, result.net_profit) == ("INFY", date(2026, 10, 15), 2.0)


def test_flow_data_carries_the_covered_stretch_and_is_absent_when_nothing_was_imported() -> None:
    data = run(flow_data(_Flows((DAY - timedelta(days=9), DAY)), DAY))
    assert data.covered_from == DAY - timedelta(days=9) and data.covered_through == DAY
    assert data.deals[0].client == "A" and data.institutional[0].net_value == -3.0
    assert run(flow_data(_Flows(None), DAY)).covered_through is None
