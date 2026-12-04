"""The Skeptic's review of what the analysts said: disagreement, missing agents, stale data."""

from datetime import date
from typing import Any

from stocksense_agents.base import AgentReport
from stocksense_agents.review import review_reports

DAY = date(2026, 12, 3)


def _report(agent: str, status: str = "ok", stance: str = "neutral") -> AgentReport:
    return AgentReport(agent, "INFY", DAY, status, stance, f"{agent} summary")  # type: ignore[arg-type]


def _checks(*reports: AgentReport, belief: Any = None, behind: int = 0) -> list[str]:
    return [c.check for c in review_reports(list(reports), belief, sessions_behind=behind)]


def test_agents_that_agree_with_fresh_data_raise_nothing() -> None:
    assert _checks(_report("technical", stance="positive"), _report("quant")) == []


def test_agents_leaning_opposite_ways_are_challenged() -> None:
    found = review_reports(
        [_report("technical", stance="positive"), _report("news", stance="negative")],
        None,
        sessions_behind=0,
    )
    (challenge,) = found
    assert challenge.check == "agents_disagree"
    assert "technical" in challenge.rationale and "news" in challenge.rationale


def test_a_missing_or_failed_agent_is_named() -> None:
    assert _checks(_report("quant", "no_data"), _report("regime", "failed")) == [
        "agent_unavailable",
        "agent_unavailable",
    ]


def test_stale_data_and_a_no_edge_belief_are_challenged() -> None:
    belief = {"no_edge": True, "no_edge_reasons": ["market data is stale"]}
    assert _checks(_report("quant"), belief=belief, behind=2) == ["stale_data", "no_edge"]
