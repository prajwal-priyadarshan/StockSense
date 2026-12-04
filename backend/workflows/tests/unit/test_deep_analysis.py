"""Deep analysis: the analysts run side by side, each reports as it finishes, and one failing
agent leaves a labelled, partial report instead of a failed run."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from stocksense_workflows import workflows
from stocksense_workflows.activities import AnalysisRequest
from temporalio.exceptions import ActivityError

REQUEST = AnalysisRequest("deep-x", "INFY", 5, "2026-12-04", "tenant")


def _install(
    monkeypatch: pytest.MonkeyPatch, broken: str | None = None, source: str = "template"
) -> dict[str, Any]:
    seen: dict[str, Any] = {"calls": [], "running": 0, "peak": 0}

    async def execute_activity(activity: Any, arg: Any = None, **kwargs: Any) -> Any:
        args = list(kwargs.get("args") or [arg])
        name = activity.__name__
        seen["calls"].append(name)
        if name == "pin_snapshot":
            return {"data_through": "2026-12-03", "sessions_behind": 0}
        if name == "run_agent":
            seen["running"] += 1
            seen["peak"] = max(seen["peak"], seen["running"])
            await asyncio.sleep(0.01)
            seen["running"] -= 1
            agent = args[1]
            if agent == broken:
                raise ActivityError(
                    "boom", scheduled_event_id=1, started_event_id=2, identity="w",
                    activity_type="run_agent", activity_id="1", retry_state=None,
                )  # fmt: skip
            return {"agent": agent, "status": "ok", "stance": "neutral", "summary": agent}
        if name == "skeptic_review":
            seen["reviewed"] = args[1]
            return []
        if name == "read_belief_facts":
            return ["INFY fact"]
        if name == "narrate_analysis":
            seen["facts"] = args[1]
            return {"text": "t", "source": source, "reasons": [], "facts": args[1]}
        if name == "critique_report":
            return [{"check": "model_review", "severity": "note", "rationale": "overconfident"}]
        seen["saved"] = args
        return None

    monkeypatch.setattr(workflows.workflow, "execute_activity", execute_activity)
    monkeypatch.setattr(workflows.workflow, "patched", lambda _: True)
    return seen


def test_the_stages_run_in_order_with_the_analysts_side_by_side(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _install(monkeypatch)
    run = workflows.DeepAnalysisWorkflow()
    result = asyncio.run(run.run(REQUEST))
    assert seen["peak"] == 6  # every analyst was running at once
    stages = result["stages"]
    assert [s for s in stages if not s.startswith("agent:")] == [
        "pin_snapshot", "run_analysts", "skeptic_review", "read_belief", "narrate", "save", "done",
    ]  # fmt: skip
    assert sorted(s for s in stages if s.startswith("agent:")) == [
        "agent:flow:ok", "agent:fundamental:ok", "agent:news:ok", "agent:quant:ok",
        "agent:regime:ok", "agent:technical:ok",
    ]  # fmt: skip
    assert [r["agent"] for r in result["agents"]] == list(workflows.AGENT_NAMES)
    assert workflows.AGENT_NAMES == ("technical", "quant", "regime", "news", "fundamental", "flow")
    assert result["partial"] is False


def test_an_agent_that_fails_gives_a_partial_report_that_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _install(monkeypatch, broken="quant")
    result = asyncio.run(workflows.DeepAnalysisWorkflow().run(REQUEST))
    assert result["partial"] is True and "agent:quant:failed" in result["stages"]
    assert [r["status"] for r in seen["reviewed"]] == ["ok", "failed", "ok", "ok", "ok", "ok"]
    assert any("partial" in reason for reason in result["reasons"])


def test_a_model_written_report_gets_a_second_reading_kept_as_advice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _install(monkeypatch, source="llm")
    result = asyncio.run(workflows.DeepAnalysisWorkflow().run(REQUEST))
    assert "critique_report" in seen["calls"]
    assert result["challenges"][-1]["rationale"] == "overconfident"


def test_the_plain_template_is_not_sent_for_a_second_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _install(monkeypatch)
    asyncio.run(workflows.DeepAnalysisWorkflow().run(REQUEST))
    assert "critique_report" not in seen["calls"]
