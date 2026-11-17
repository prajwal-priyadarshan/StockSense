"""GET /v1/dashboard (TRD §7.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_schemas import BeliefSummaryModel, DashboardResponse, QuoteModel

from stocksense_gateway.auth import tenant_of as ctx_of

router = APIRouter()

# PHASE-04 §16 (2026-10-13): the dashboard's belief panel shows one horizon per symbol, read from
# the Redis hot copy rather than the ledger - a dashboard load should never cost a Postgres query
# per watchlist symbol. 5 sessions is the horizon the rest of the dev tooling (the screener,
# trading policy) treats as the default.
DASHBOARD_BELIEF_HORIZON = 5


def _belief_summary(cached: dict[str, object] | None) -> BeliefSummaryModel | None:
    if cached is None:
        return None
    probabilities = cached.get("probabilities")
    if not isinstance(probabilities, dict):
        return None
    return BeliefSummaryModel(
        horizon=DASHBOARD_BELIEF_HORIZON,
        rerate=float(probabilities.get("rerate", 0.0)),
        range=float(probabilities.get("range", 0.0)),
        derate=float(probabilities.get("derate", 0.0)),
        no_edge=bool(cached.get("no_edge", False)),
    )


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(request: Request) -> DashboardResponse:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    symbols = await state.watchlist_repo.current(ctx, ctx.user_id, state.clock.now())

    quotes = []
    for symbol in symbols:
        raw = await state.live_state.get_quote(symbol)
        if not raw:
            continue
        cached_belief = await state.belief_hot_copy.get_belief(symbol, DASHBOARD_BELIEF_HORIZON)
        quotes.append(
            QuoteModel(
                symbol=symbol,
                ltp=float(raw.get("ltp", 0)),
                change=0.0,
                change_pct=0.0,
                volume=int(raw.get("volume", 0)),
                belief=_belief_summary(cached_belief),
            )
        )

    return DashboardResponse(market_status=state.clock.market_session().value, quotes=quotes, seq=0)
