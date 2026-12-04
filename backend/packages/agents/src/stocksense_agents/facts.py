"""Turn computed results into the numbered facts the Narrator may cite (PHASE-05 §6.7).

Every number here is formatted from a stored value. The Narrator can only phrase these facts, and
the numeric check rejects any number that is not in them, so the wording stays grounded.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from stocksense_belief.labels import describe_key

from stocksense_agents.narrator import Fact

SCENARIO_LABELS: Mapping[str, str] = {
    "rerate": "re-rating",
    "range": "range-bound",
    "derate": "de-rating",
}


def _range_bound(probs: Mapping[str, float]) -> str:
    """ "range-bound 72%, " when stored, else nothing (older rows have no range share)."""
    return f"range-bound {probs['range']:.0%}, " if "range" in probs else ""


MAX_AGENT_EVIDENCE = 4


def sessions(count: int) -> str:
    """ "1 session" or "5 sessions": a horizon of one session is not "1 sessions"."""
    return f"{count} session" if count == 1 else f"{count} sessions"


def belief_facts(belief: Mapping[str, Any], *, horizon: int, symbol: str) -> list[Fact]:
    """Facts for one symbol's belief at one horizon, including why it is or is not actionable."""
    facts: list[Fact] = []
    probs: Mapping[str, float] = belief["probabilities"]
    for name in ("rerate", "range", "derate"):
        facts.append(
            Fact(
                fact_id=f"F{len(facts) + 1}",
                text=f"{symbol} over {sessions(horizon)}: {SCENARIO_LABELS[name]} "
                f"probability {probs[name]:.0%}.",
            )
        )
    for key, weight in belief.get("top_keys", [])[:3]:
        facts.append(
            Fact(
                fact_id=f"F{len(facts) + 1}",
                text=f'"{describe_key(key)}" carries weight {float(weight):.2f} in this belief.',
            )
        )
    if belief.get("no_edge"):
        for reason in belief.get("no_edge_reasons", []):
            facts.append(Fact(fact_id=f"F{len(facts) + 1}", text=f"No edge: {reason}."))
    else:
        facts.append(
            Fact(
                fact_id=f"F{len(facts) + 1}",
                text="The belief clears the no-edge checks at this horizon.",
            )
        )
    return facts


def screener_facts(rows: Sequence[Mapping[str, Any]], *, horizon: int, side: str) -> list[Fact]:
    facts: list[Fact] = []
    for row in rows:
        probs: Mapping[str, float] = row["probabilities"]
        facts.append(
            Fact(
                fact_id=f"F{len(facts) + 1}",
                text=f"{row['symbol']} over {sessions(horizon)}: {side} score "
                f"{float(row['score']):+.2f} (re-rating {probs['rerate']:.0%}, "
                f"{_range_bound(probs)}de-rating {probs['derate']:.0%}).",
            )
        )
    return facts


def calibration_facts(windows: Sequence[Mapping[str, Any]], *, model: str) -> list[Fact]:
    facts: list[Fact] = []
    for row in windows:
        if row["model"] != model or row["window"] < 10**9:
            continue
        facts.append(
            Fact(
                fact_id=f"F{len(facts) + 1}",
                text=f"{model} at {sessions(row['horizon'])}: {row['n']} resolved forecasts, "
                f"80% coverage {row['coverage_80']:.1%}, mean Brier {row['mean_brier']:.3f}.",
            )
        )
    return facts


def forecast_facts(
    *, symbol: str, horizon: int, issue_close: float, quantiles: Mapping[str, float], maturity: str
) -> list[Fact]:
    """The 50% and 80% price bands, from the log-return quantiles and the issue close."""

    def price(level: str) -> float:
        return issue_close * math.exp(quantiles[level])

    return [
        Fact(
            fact_id="F1",
            text=f"{symbol} {horizon}-session 80% price band from {price('0.1'):,.2f} to "
            f"{price('0.9'):,.2f}, measured from the close of {issue_close:,.2f}.",
        ),
        Fact(
            fact_id="F2",
            text=f"The 50% band runs from {price('0.25'):,.2f} to {price('0.75'):,.2f}; "
            f"the forecast matures on {maturity}.",
        ),
    ]


def agent_facts(report: Mapping[str, Any], *, title: str, symbol: str) -> list[Fact]:
    """What one agent said about a stock, with the words or numbers each point rests on."""
    texts = [
        f"The {title}'s view of {symbol} as of {report['as_of']}: {report['stance']}."
        if report["status"] == "ok"
        else f"The {title} gave no view of {symbol} as of {report['as_of']}.",
        str(report["summary"]),
    ]
    for item in list(report.get("evidence") or [])[:MAX_AGENT_EVIDENCE]:
        sources = item.get("sources") or []
        cited = f' Source: "{sources[0]["value"]}"' if sources else ""
        texts.append(f"{item['description']} ({item['day']}).{cited}")
    return [Fact(fact_id=f"F{i + 1}", text=t) for i, t in enumerate(texts)]
