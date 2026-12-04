"""Agent reports against a real database: stored once, and the newest per agent read back."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from stocksense_data_access import PostgresPool
from stocksense_data_access.agent_reports_repo import AgentReportsRepository

from tests.integration.conftest import _with_pool

AT = datetime(2026, 12, 4, 11, 0, tzinfo=UTC)


def _report(report_id: str, agent: str, day: int, stance: str) -> dict[str, Any]:
    return {
        "report_id": report_id,
        "symbol": "INFY",
        "agent": agent,
        "as_of": date(2026, 12, day),
        "status": "ok",
        "stance": stance,
        "summary": "s",
        "evidence": [{"evidence_key": "technical.gap_up:weak"}],
        "metrics": {"signals": 1.0},
        "data_through": date(2026, 12, day),
        "known_time": AT + timedelta(days=day),
    }


def test_the_newest_report_per_agent_is_read_and_a_repeat_adds_nothing(scratch_dsn: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = AgentReportsRepository(pool)
        old, new = (
            _report("a", "technical", 2, "negative"),
            _report("b", "technical", 3, "positive"),
        )
        await repo.save_many([old, new, _report("c", "quant", 3, "neutral")])
        await repo.save_many([new])
        latest = await repo.latest_for_symbol("INFY")
        assert [(r["agent"], r["stance"]) for r in latest] == [
            ("quant", "neutral"),
            ("technical", "positive"),
        ]
        assert latest[1]["evidence"][0]["evidence_key"] == "technical.gap_up:weak"
        assert len(await repo.latest_stances()) == 2

    _with_pool(scratch_dsn, go)
