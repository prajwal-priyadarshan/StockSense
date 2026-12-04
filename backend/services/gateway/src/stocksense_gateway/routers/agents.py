"""The analyst agents (MULTI-AGENT-PLATFORM-PLAN phase 2): who they are, what each said about a
stock, and the stance each takes on every stock. Shared market analysis, read only."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_agents.analysts import ANALYSTS
from stocksense_agents.review import disagreements
from stocksense_schemas import (
    AgentReportModel,
    AgentRosterModel,
    AgentStanceModel,
    AgentTrustModel,
    DisagreementModel,
)

router = APIRouter()


@router.get("/agents", response_model=list[AgentRosterModel])
async def get_agents(request: Request) -> list[AgentRosterModel]:
    state = request.app.state.app_state
    reliability = await state.beliefs_repo.reliability_snapshot()
    stances = await state.agent_reports.latest_stances()
    roster = []
    for analyst in ANALYSTS:
        mine = [s for s in stances if s["agent"] == analyst.name]
        trust = [
            AgentTrustModel(horizon=r["horizon"], weight=r["weight"], n_resolved=r["n_resolved"])
            for r in reliability["sources"]
            if analyst.scored and r["source"] == analyst.source
        ]
        roster.append(
            AgentRosterModel(
                name=analyst.name,
                title=analyst.title,
                looks_at=analyst.looks_at,
                scored=analyst.scored,
                trust=trust,
                reporting=sum(1 for s in mine if s["status"] == "ok"),
                without_view=sum(1 for s in mine if s["status"] != "ok"),
            )
        )
    return roster


@router.get("/agents/stances", response_model=list[AgentStanceModel])
async def get_stances(request: Request) -> list[AgentStanceModel]:
    rows = await request.app.state.app_state.agent_reports.latest_stances()
    return [AgentStanceModel.model_validate(row) for row in rows]


@router.get("/agents/disagreements", response_model=list[DisagreementModel])
async def get_disagreements(request: Request) -> list[DisagreementModel]:
    """Stocks on which agents lean opposite ways today, the most evenly split first."""
    rows = await request.app.state.app_state.agent_reports.latest_stances()
    return [DisagreementModel.model_validate(d, from_attributes=True) for d in disagreements(rows)]


@router.get("/stocks/{symbol}/agents", response_model=list[AgentReportModel])
async def get_stock_agents(symbol: str, request: Request) -> list[AgentReportModel]:
    """Each agent's latest report on the stock, in the roster's order."""
    rows = await request.app.state.app_state.agent_reports.latest_for_symbol(symbol.upper())
    order = {a.name: i for i, a in enumerate(ANALYSTS)}
    scored = {a.name: a.scored for a in ANALYSTS}
    return [
        AgentReportModel.model_validate({**row, "scored": scored.get(row["agent"], False)})
        for row in sorted(rows, key=lambda r: order.get(r["agent"], len(order)))
    ]
