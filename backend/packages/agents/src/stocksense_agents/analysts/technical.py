"""The Technical Analyst: price trend, breakouts, gaps and volume. No language model."""

from __future__ import annotations

from stocksense_agents.analysts.price import price_evidence, usable_series
from stocksense_agents.base import AgentReport, AnalysisContext, no_data, stance_of


class TechnicalAnalyst:
    name = "technical"
    source = "technical"
    title = "Technical Analyst"
    looks_at = "Price trend, breakouts, gaps and volume"
    scored = True

    def analyse(self, context: AnalysisContext) -> AgentReport:
        series = usable_series(context)
        if isinstance(series, str):
            return no_data(self.name, context, series)
        evidence = price_evidence(context.symbol, series, self.source)
        if evidence:
            latest = evidence[0]
            summary = (
                f"{len(evidence)} price signal{'s' if len(evidence) != 1 else ''} still in effect. "
                f"Latest, on {latest.day.isoformat()}: {latest.description.lower()}."
            )
        else:
            summary = "No price signal is in effect."
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            stance_of(evidence),
            summary,
            evidence,
            {"signals": float(len(evidence))},
            series.dates[-1],
        )
