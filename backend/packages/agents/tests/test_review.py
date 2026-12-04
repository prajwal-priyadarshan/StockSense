"""The Skeptic's review of what the analysts said: disagreement, missing agents, stale data."""

from datetime import date
from typing import Any

from stocksense_agents.base import AgentReport, EvidenceItem, SourceRef
from stocksense_agents.review import disagreements, review_reports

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


def _evidence(sources: int, kind: str = "document") -> Any:
    return EvidenceItem(
        "event.order_win.positive:strong", "Order win: a large order", 1, "strong", 10.0, DAY, 0,
        tuple(SourceRef(kind, f"d{i}", "quote") for i in range(sources)),  # type: ignore[arg-type]
    )  # fmt: skip


def _news(*items: Any) -> AgentReport:
    return AgentReport("news", "INFY", DAY, "ok", "positive", "news", items)


def test_a_claim_resting_on_one_document_is_challenged() -> None:
    (challenge,) = review_reports([_news(_evidence(1))], None, sessions_behind=0)
    assert challenge.check == "single_source" and "a large order" in challenge.rationale
    assert _checks(_news(_evidence(2))) == []
    assert _checks(_news(_evidence(1, "bar"))) == []


def test_disagreement_widens_the_quoted_range() -> None:
    quant = AgentReport(
        "quant", "INFY", DAY, "ok", "positive", "q",
        metrics={"range80_down_5": -0.05, "range80_up_5": 0.06},
    )  # fmt: skip
    reports = [quant, _report("news", stance="negative")]
    (challenge,) = review_reports(reports, None, sessions_behind=0, horizon=5)
    assert "-5.0% to +6.0%" in challenge.rationale and "-6.2% to +7.6%" in challenge.rationale


def test_disagreements_list_stocks_where_agents_lean_opposite_ways() -> None:
    def row(symbol: str, agent: str, stance: str, status: str = "ok") -> dict[str, object]:
        return {
            "symbol": symbol,
            "agent": agent,
            "stance": stance,
            "status": status,
            "as_of": date(2026, 12, 4),
        }

    found = disagreements(
        [
            row("TCS", "technical", "positive"),
            row("TCS", "quant", "negative"),
            row("INFY", "technical", "positive"),
            row("INFY", "quant", "neutral"),
            row("SBIN", "technical", "positive"),
            row("SBIN", "quant", "negative", "no_data"),
        ]
    )
    assert [d.symbol for d in found] == ["TCS"]
    assert found[0].positive == ("technical",) and found[0].negative == ("quant",)
