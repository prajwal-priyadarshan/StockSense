"""The Flow agent: large bulk and block deals in a stock, with the market's institutional money as
background.

A deal has a buyer and a seller, so only the net matters: the quantity bought less the quantity
sold by those named, sized against the stock's usual volume. Institutional figures cover the whole
market and say nothing about one stock, so they are reported and not turned into evidence."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Final

from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    Deal,
    EvidenceItem,
    FlowData,
    SourceRef,
    no_data,
    stance_of,
)

WINDOW_SESSIONS: Final = 10
MONEY_SESSIONS: Final = 5
VOLUME_SESSIONS: Final = 20
HALF_LIFE_SESSIONS: Final = 5.0
# Net quantity as a share of usual daily volume.
WEAK_SHARE: Final = 0.01
STRONG_SHARE: Final = 0.05
# Longer than a weekend with a holiday either side.
STALE_AFTER: Final = timedelta(days=5)
CLIENTS_NAMED: Final = 3


class FlowAnalyst:
    name = "flow"
    source = "flow"
    title = "Flow Analyst"
    looks_at = "bulk and block deals, and institutional money in the market"
    scored = False

    def analyse(self, context: AnalysisContext) -> AgentReport:
        flows = context.flows
        if flows is None or flows.covered_through is None:
            return no_data(self.name, context, "no bulk or block deal files have been imported")
        if flows.covered_through < context.as_of - STALE_AFTER:
            return no_data(
                self.name,
                context,
                f"deal files are imported only up to {flows.covered_through.isoformat()}",
            )
        window = context.market.sessions(context.as_of)[-WINDOW_SESSIONS:]
        evidence = self._evidence(context, flows, window)
        metrics, money = _money(flows, window[-MONEY_SESSIONS:])
        if evidence:
            said = f"Latest, on {evidence[0].day.isoformat()}: {evidence[0].description}."
        else:
            if flows.covered_from and window and flows.covered_from > window[0]:
                since = f"since {flows.covered_from.isoformat()}, as far back as the files go"
            else:
                since = f"in the last {WINDOW_SESSIONS} sessions"
            said = f"No notable net bulk or block deals {since}."
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            stance_of(evidence),
            " ".join(filter(None, (said, money))),
            evidence=evidence,
            metrics=metrics,
            data_through=min(flows.covered_through, context.as_of),
        )

    def _evidence(
        self, context: AnalysisContext, flows: FlowData, window: list[date]
    ) -> tuple[EvidenceItem, ...]:
        series = context.series.up_to(context.as_of)
        by_day: dict[date, list[Deal]] = {}
        for deal in flows.deals:
            if deal.symbol == context.symbol and deal.trade_date in window:
                by_day.setdefault(deal.trade_date, []).append(deal)
        items = []
        for day in sorted(by_day, reverse=True):
            deals = by_day[day]
            before = [v for d, v in zip(series.dates, series.volumes, strict=True) if d < day]
            usual = before[-VOLUME_SESSIONS:]
            if not usual or sum(usual) <= 0:
                continue
            net = sum(d.quantity if d.side == "buy" else -d.quantity for d in deals)
            share = abs(net) / (sum(usual) / len(usual))
            if share < WEAK_SHARE:
                continue
            buying = net > 0
            strength = "strong" if share >= STRONG_SHARE else "weak"
            largest = sorted(
                (d for d in deals if (d.side == "buy") == buying),
                key=lambda d: (-d.quantity, d.client),
            )[:CLIENTS_NAMED]
            who = ", ".join(f"{d.client} ({d.quantity:,.0f} at {d.price:,.2f})" for d in largest)
            verb = "buying" if buying else "selling"
            items.append(
                EvidenceItem(
                    evidence_key=f"flow.deals.{verb}:{strength}",
                    description=f"Net {verb} in large deals, {share:.0%} of usual daily volume",
                    direction=1 if buying else -1,
                    strength=strength,  # type: ignore[arg-type]
                    half_life_sessions=HALF_LIFE_SESSIONS,
                    day=day,
                    age_sessions=sum(1 for s in window if s > day),
                    sources=(
                        SourceRef(
                            "deal",
                            f"{context.symbol}|{day.isoformat()}",
                            f"net {'bought' if buying else 'sold'} {abs(net):,.0f} shares; "
                            f"largest: {who}",
                        ),
                    ),
                )
            )
        return tuple(items)


def _money(flows: FlowData, sessions: list[date]) -> tuple[dict[str, float], str]:
    """Net institutional buying across the market over the recent sessions, in rupees crore."""
    metrics: dict[str, float] = {}
    sentences = []
    for category, who in (("fii", "Foreign institutions"), ("dii", "Domestic institutions")):
        days = [
            f for f in flows.institutional if f.category == category and f.trade_date in sessions
        ]
        if not days:
            continue
        net = round(sum(f.net_value for f in days), 2)
        metrics[f"{category}_net_{MONEY_SESSIONS}d"] = net
        sentences.append(
            f"{who} {'bought' if net > 0 else 'sold'} a net Rs {abs(net):,.0f} crore across "
            f"the market over {len(days)} sessions."
        )
    return metrics, " ".join(sentences)
