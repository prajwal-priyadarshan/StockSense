"""The Fundamental agent: the latest quarterly results against the same quarter a year earlier.

All the arithmetic is code. Indian results are seasonal, so only the year-earlier quarter is a fair
comparison, and consolidated figures are never set against standalone ones. The evidence is context
only until there is enough history to fit likelihood ratios."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Final

from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    EvidenceItem,
    FinancialResult,
    SourceRef,
    no_data,
    stance_of,
)

HALF_LIFE_SESSIONS: Final = 20.0
# About one and a half quarters: older than this, newer results should have been imported.
STALE_AFTER: Final = timedelta(days=135)
# Per share growth further than this from profit growth means the number of shares changed (a
# bonus or split), so the two years' per-share figures are not comparable.
SHARE_COUNT_TOLERANCE: Final = 0.2
# What a change must reach to be evidence, and to be strong evidence.
THRESHOLDS: Final = {
    "revenue_growth": (0.05, 0.15),
    "profit_growth": (0.10, 0.25),
    "eps_growth": (0.10, 0.25),
    "margin": (1.0, 3.0),  # percentage points
}
NAMES: Final = {
    "revenue_growth": "Revenue",
    "profit_growth": "Net profit",
    "eps_growth": "Earnings per share",
}


def _latest_pair(results: list[FinancialResult]) -> tuple[FinancialResult, FinancialResult | None]:
    """The newest quarter known, preferring consolidated figures, and the one a year before it on
    the same basis. A later publication of a quarter replaces an earlier one."""
    newest: dict[tuple[str, date], FinancialResult] = {}
    for r in sorted(results, key=lambda r: r.published):
        newest[(r.basis, r.period_end)] = r
    latest = max(newest.values(), key=lambda r: (r.period_end, r.basis == "consolidated"))
    year_before = [
        r
        for r in newest.values()
        if r.basis == latest.basis and abs((latest.period_end - r.period_end).days - 365) <= 10
    ]
    return latest, year_before[0] if year_before else None


def _growth(now: float | None, before: float | None) -> float | None:
    """Defined only between two positive figures."""
    if now is None or before is None or now <= 0 or before <= 0:
        return None
    return now / before - 1


def _same_share_count(eps_growth: float, profit_growth: float) -> bool:
    return abs((1 + eps_growth) / (1 + profit_growth) - 1) <= SHARE_COUNT_TOLERANCE


def _margin(r: FinancialResult, operating: bool) -> float | None:
    profit = r.operating_profit if operating else r.net_profit
    if profit is None or not r.revenue or r.revenue <= 0:
        return None
    return 100 * profit / r.revenue


def _changes(now: FinancialResult, before: FinancialResult) -> dict[str, float]:
    changes: dict[str, float] = {}
    revenue = _growth(now.revenue, before.revenue)
    profit = _growth(now.net_profit, before.net_profit)
    eps = _growth(now.eps, before.eps)
    if revenue is not None:
        changes["revenue_growth"] = revenue
    if profit is not None:
        changes["profit_growth"] = profit
    if eps is not None and profit is not None and _same_share_count(eps, profit):
        changes["eps_growth"] = eps
    operating = now.operating_profit is not None and before.operating_profit is not None
    after, earlier = _margin(now, operating), _margin(before, operating)
    if after is not None and earlier is not None:
        changes["margin"] = after - earlier
    return {k: round(v, 4) for k, v in changes.items()}


def _swing(now: FinancialResult, before: FinancialResult) -> tuple[str, int] | None:
    if now.net_profit is None or before.net_profit is None:
        return None
    if now.net_profit > 0 >= before.net_profit:
        return "Turned to a profit from a loss a year earlier", 1
    if now.net_profit <= 0 < before.net_profit:
        return "Turned to a loss from a profit a year earlier", -1
    return None


def _describe(measure: str, change: float) -> str:
    way = "up" if change > 0 else "down"
    if measure == "margin":
        return f"Profit margin {way} {abs(change):.1f} points on the same quarter a year earlier"
    return f"{NAMES[measure]} {way} {abs(change):.0%} on the same quarter a year earlier"


def _figures(r: FinancialResult) -> str:
    parts = [
        f"{label} {value:,.{places}f}"
        for label, value, places in (
            ("revenue", r.revenue, 0),
            ("operating profit", r.operating_profit, 0),
            ("net profit", r.net_profit, 0),
            ("EPS", r.eps, 2),
        )
        if value is not None
    ]
    return f"quarter to {r.period_end.isoformat()}: " + ", ".join(parts)


def _key(measure: str, direction: int, strength: str) -> str:
    return f"fundamental.{measure}.{'up' if direction > 0 else 'down'}:{strength}"


class FundamentalAnalyst:
    name = "fundamental"
    source = "fundamental"
    title = "Fundamental Analyst"
    looks_at = "quarterly results against the same quarter a year earlier"
    scored = False

    def analyse(self, context: AnalysisContext) -> AgentReport:
        known = [
            r
            for r in context.results
            if r.symbol == context.symbol and r.published <= context.as_of
        ]
        if not known:
            return no_data(self.name, context, "no quarterly results have been imported")
        latest, before = _latest_pair(known)
        if context.as_of - latest.published > STALE_AFTER:
            return no_data(
                self.name,
                context,
                f"the latest results imported were published on {latest.published.isoformat()}",
            )
        if before is None:
            return no_data(
                self.name,
                context,
                f"no {latest.basis} results for the same quarter a year earlier to compare "
                f"with the quarter to {latest.period_end.isoformat()}",
            )
        changes = _changes(latest, before)
        evidence = self._evidence(context, latest, before, changes)
        if evidence:
            said = "; ".join(e.description for e in evidence)
        else:
            said = "no figure moved much on the same quarter a year earlier"
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            stance_of(evidence),
            f"Results for the quarter to {latest.period_end.isoformat()} ({latest.basis}): {said}.",
            evidence=evidence,
            metrics=changes,
            data_through=latest.published,
        )

    def _evidence(
        self,
        context: AnalysisContext,
        latest: FinancialResult,
        before: FinancialResult,
        changes: dict[str, float],
    ) -> tuple[EvidenceItem, ...]:
        found: list[tuple[str, int, str, str]] = []  # measure, direction, strength, words
        swing = _swing(latest, before)
        if swing:
            found.append(("profit_growth", swing[1], "strong", swing[0]))
        for measure, change in changes.items():
            weak, strong = THRESHOLDS[measure]
            if abs(change) >= weak:
                strength = "strong" if abs(change) >= strong else "weak"
                found.append(
                    (measure, 1 if change > 0 else -1, strength, _describe(measure, change))
                )
        age = sum(1 for s in context.market.sessions(context.as_of) if s > latest.published)
        source = SourceRef(
            "result",
            f"{context.symbol}|{latest.period_end.isoformat()}|{latest.basis}",
            f"{_figures(latest)}. A year earlier, {_figures(before)}",
            latest.url,
        )
        return tuple(
            EvidenceItem(
                evidence_key=_key(measure, direction, strength),
                description=words,
                direction=direction,
                strength=strength,  # type: ignore[arg-type]
                half_life_sessions=HALF_LIFE_SESSIONS,
                day=latest.published,
                age_sessions=age,
                sources=(source,),
            )
            for measure, direction, strength, words in found
        )
