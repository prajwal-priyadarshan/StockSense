"""The Regime Analyst: is the market calm or volatile. No language model.

Its evidence is context only: no likelihood ratio is fitted for it, so it moves no belief. The
regime changes only a few times in the stored history, and each change touches every stock at once,
so a fitted ratio would rest on a handful of independent cases while appearing to rest on hundreds.
"""

from __future__ import annotations

from typing import Final

from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    EvidenceItem,
    SourceRef,
    no_data,
)

CHANGE_HALF_LIFE: Final = 10.0
CHANGE_LOOKBACK: Final = 10  # sessions in which a change of regime is still news


class RegimeAnalyst:
    name = "regime"
    source = "regime"
    title = "Regime Analyst"
    looks_at = "Whether the market is calm or volatile"
    scored = False

    def analyse(self, context: AnalysisContext) -> AgentReport:
        today = context.market.regime(context.as_of)
        if today is None:
            return no_data(self.name, context, "too little market history to read a regime")
        evidence = self._latest_change(context)
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            "neutral",
            f"The market is {today.label} ({today.probability:.0%}); 20-session volatility is "
            f"{today.annualised_vol:.0%} a year. Calm or volatile is relative to the stored "
            "history.",
            evidence,
            {"probability": today.probability, "annualised_vol": today.annualised_vol},
            today.as_of,
        )

    def _latest_change(self, context: AnalysisContext) -> tuple[EvidenceItem, ...]:
        sessions = context.market.sessions(context.as_of)[-(CHANGE_LOOKBACK + 1) :]
        for age, i in enumerate(range(len(sessions) - 1, 0, -1)):
            now, before = context.market.regime(sessions[i]), context.market.regime(sessions[i - 1])
            if now is None or before is None or now.label == before.label:
                continue
            return (
                EvidenceItem(
                    evidence_key=f"regime.market_{now.label}:weak",
                    description=f"The market turned {now.label}",
                    direction=0,
                    strength="weak",
                    half_life_sessions=CHANGE_HALF_LIFE,
                    day=sessions[i],
                    age_sessions=age,
                    sources=(
                        SourceRef(
                            "market",
                            f"market|{sessions[i].isoformat()}",
                            f"20-session volatility {now.annualised_vol:.1%} a year, from "
                            f"{before.annualised_vol:.1%} the session before",
                        ),
                    ),
                ),
            )
        return ()
