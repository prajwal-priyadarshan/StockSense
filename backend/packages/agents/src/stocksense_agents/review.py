"""The Skeptic's review of an analysis: what a careful reader should hold against it.

These checks read what the analysts and the belief already say; they change no probability. The
belief engine applies the Skeptic's weighting checks itself (`skeptic.run_skeptic`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final, Literal

from stocksense_agents.base import AgentReport

# How much wider the range is read when analysts lean opposite ways, in log terms.
DISAGREEMENT_WIDEN: Final = 1.25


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
    horizon: int | None = None,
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
                f"{', '.join(up)} lean up while {', '.join(down)} lean down"
                f"{_widened(reports, horizon)}",
            )
        )
    found.extend(_single_source(reports))
    if belief is not None and belief.get("no_edge"):
        reasons = "; ".join(str(r) for r in belief.get("no_edge_reasons", []))
        found.append(ReviewChallenge("no_edge", "note", f"the belief is no edge: {reasons}"))
    return found


def _single_source(reports: Sequence[AgentReport]) -> list[ReviewChallenge]:
    """Claims read out of text that only one document supports."""
    return [
        ReviewChallenge(
            "single_source",
            "note",
            f'the {report.agent} agent\'s claim "{item.description}" rests on one document only',
        )
        for report in reports
        for item in report.evidence
        if len(item.sources) == 1 and item.sources[0].kind == "document"
    ]


def _widened(reports: Sequence[AgentReport], horizon: int | None) -> str:
    """The quant range read wider, since the analysts do not agree which way it leans."""
    for report in reports:
        down = report.metrics.get(f"range80_down_{horizon}")
        up = report.metrics.get(f"range80_up_{horizon}")
        if down is not None and up is not None:
            wider = [(1 + x) ** DISAGREEMENT_WIDEN - 1 for x in (down, up)]
            return (
                f", so read the 80 percent range of {down:+.1%} to {up:+.1%} as "
                f"{wider[0]:+.1%} to {wider[1]:+.1%}"
            )
    return ""


@dataclass(frozen=True)
class Disagreement:
    symbol: str
    as_of: date
    positive: tuple[str, ...]  # agent names
    negative: tuple[str, ...]


def disagreements(stances: Sequence[Mapping[str, Any]]) -> list[Disagreement]:
    """Stocks where agents with a view lean opposite ways, from each agent's newest stance. The
    most evenly split come first: two against two says more than three against one."""
    by_symbol: dict[str, list[Mapping[str, Any]]] = {}
    for row in stances:
        if row["status"] == "ok":
            by_symbol.setdefault(row["symbol"], []).append(row)
    found = []
    for symbol, rows in by_symbol.items():
        positive = tuple(sorted(r["agent"] for r in rows if r["stance"] == "positive"))
        negative = tuple(sorted(r["agent"] for r in rows if r["stance"] == "negative"))
        if positive and negative:
            as_of = min(r["as_of"] for r in rows if r["stance"] != "neutral")
            found.append(Disagreement(symbol, as_of, positive, negative))
    return sorted(
        found,
        key=lambda d: (
            -min(len(d.positive), len(d.negative)),
            -len(d.positive) - len(d.negative),
            d.symbol,
        ),
    )
