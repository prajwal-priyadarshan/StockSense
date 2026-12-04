"""A deep-analysis report read back from the database holds lists, not JSON text."""

from __future__ import annotations

from datetime import date

from stocksense_data_access import AnalysisReportsRepository, PostgresPool

from tests.integration.conftest import TENANT_A, _ctx, _with_pool


def test_a_saved_report_comes_back_with_its_agents_and_challenges(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = AnalysisReportsRepository(pool)
        await repo.save(
            _ctx(TENANT_A),
            workflow_id="deep-x",
            symbol="INFY",
            horizon=5,
            snapshot_date=date(2026, 12, 3),
            stages=["pin_snapshot", "done"],
            narrative="n",
            answer_source="template",
            reasons=[],
            facts=["f"],
            agents=[{"agent": "quant", "status": "ok"}],
            challenges=[{"check": "stale_data"}],
        )
        report = await repo.get(_ctx(TENANT_A), "deep-x")
        assert report is not None and report["stages"] == ["pin_snapshot", "done"]
        assert report["agents"][0]["agent"] == "quant"
        assert report["challenges"][0]["check"] == "stale_data"

    _with_pool(tenants, go)
