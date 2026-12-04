"""Run every analyst agent over the universe for one day and store what each said."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import date, datetime
from typing import Any

from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    DailySeries,
    MarketView,
    run_analyst,
)

from stocksense_auditor.beliefs import SymbolHistory


def market_view(histories: Mapping[str, SymbolHistory]) -> MarketView:
    return MarketView(
        {s: dict(zip(h.dates, h.closes, strict=True)) for s, h in sorted(histories.items())}
    )


def context_for(
    symbol: str, as_of: date, history: SymbolHistory, market: MarketView
) -> AnalysisContext:
    series = DailySeries(history.dates, history.opens, history.closes, history.volumes)
    return AnalysisContext(symbol, as_of, series, market)


def analyse_universe(as_of: date, histories: Mapping[str, SymbolHistory]) -> list[AgentReport]:
    """Every analyst's report on every symbol that has a bar for `as_of`."""
    market = market_view(histories)
    return [
        run_analyst(analyst, context_for(symbol, as_of, history, market))
        for symbol, history in sorted(histories.items())
        if history.index_of(as_of) is not None
        for analyst in ANALYSTS
    ]


def report_row(report: AgentReport, known_time: datetime) -> dict[str, Any]:
    """The report as plain data. Its identity is its content, so rerunning an unchanged analysis
    stores nothing new."""
    evidence = json.loads(json.dumps([asdict(item) for item in report.evidence], default=str))
    row: dict[str, Any] = {
        "symbol": report.symbol,
        "agent": report.agent,
        "as_of": report.as_of,
        "status": report.status,
        "stance": report.stance,
        "summary": report.summary,
        "evidence": evidence,
        "metrics": dict(report.metrics),
        "data_through": report.data_through,
    }
    row["report_id"] = hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()[:32]
    row["known_time"] = known_time
    return row
