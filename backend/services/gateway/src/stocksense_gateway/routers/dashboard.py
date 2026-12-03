"""GET /v1/dashboard (TRD §7.1): the watchlist's quotes, each with its belief at one horizon."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from stocksense_schemas import BeliefSummaryModel, DashboardResponse

from stocksense_gateway.auth import tenant_of as ctx_of
from stocksense_gateway.quotes import build_quote

router = APIRouter()

# The belief panel reads the Redis hot copy rather than the ledger, so a dashboard load never costs
# a Postgres query per symbol for beliefs (PHASE-04 §16).
DEFAULT_HORIZON = 5


def _belief_summary(cached: dict[str, object] | None, horizon: int) -> BeliefSummaryModel | None:
    if cached is None:
        return None
    probabilities = cached.get("probabilities")
    if not isinstance(probabilities, dict):
        return None
    return BeliefSummaryModel(
        horizon=horizon,
        rerate=float(probabilities.get("rerate", 0.0)),
        range=float(probabilities.get("range", 0.0)),
        derate=float(probabilities.get("derate", 0.0)),
        no_edge=bool(cached.get("no_edge", False)),
    )


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(
    request: Request,
    horizon: int = Query(default=DEFAULT_HORIZON),
    scope: str = Query(default="watchlist", pattern="^(watchlist|universe)$"),
) -> DashboardResponse:
    """Quotes for the caller's watchlist, or with `scope=universe` for every symbol that has
    daily bars, so the dashboard can show a price and day change on every row."""
    if horizon not in (1, 5, 20):
        raise HTTPException(status_code=422, detail="horizon must be 1, 5 or 20")
    state = request.app.state.app_state
    ctx = ctx_of(request)
    now = state.clock.now()
    if scope == "universe":
        symbols = sorted(await state.known_symbols())
    else:
        symbols = await state.watchlist_repo.current(ctx, ctx.user_id, now)

    quotes = []
    for symbol in symbols:
        cached = await state.belief_hot_copy.get_belief(symbol, horizon)
        quote = await build_quote(state, symbol, now, _belief_summary(cached, horizon))
        if quote is not None:
            quotes.append(quote)

    return DashboardResponse(market_status=state.clock.market_session().value, quotes=quotes, seq=0)
