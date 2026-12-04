"""The Skeptic's review of an analysis: what a careful reader should hold against it.

These checks read what the analysts and the belief already say; they change no probability. The
belief engine applies the Skeptic's weighting checks itself (`skeptic.run_skeptic`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from stocksense_agents.base import AgentReport


@dataclass(frozen=True)
class ReviewChallenge:
    check: str
    severity: Literal["note", "warning"]
    rationale: str


def review_reports(
    reports: Sequence[AgentReport],
    belief: Mapping[str, Any] | None,
    *,
    sessions_behind: int,
) -> list[ReviewChallenge]:
    found: list[ReviewChallenge] = []
    if sessions_behind > 0:
        found.append(
            ReviewChallenge(
                "stale_data",
                "warning",
                f"the daily data is {sessions_behind} trading day"
                f"{'s' if sessions_behind != 1 else ''} behind",
            )
        )
    for report in reports:
        if report.status != "ok":
            found.append(
                ReviewChallenge(
                    "agent_unavailable",
                    "warning",
                    f"the {report.agent} agent gave no view: {report.summary}",
                )
            )
    up = sorted(r.agent for r in reports if r.status == "ok" and r.stance == "positive")
    down = sorted(r.agent for r in reports if r.status == "ok" and r.stance == "negative")
    if up and down:
        found.append(
            ReviewChallenge(
                "agents_disagree",
                "warning",
                f"{', '.join(up)} lean up while {', '.join(down)} lean down",
            )
        )
    if belief is not None and belief.get("no_edge"):
        reasons = "; ".join(str(r) for r in belief.get("no_edge_reasons", []))
        found.append(ReviewChallenge("no_edge", "note", f"the belief is no edge: {reasons}"))
    return found
