"""GET /v1/dashboard (TRD §7.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_schemas import DashboardResponse, QuoteModel

router = APIRouter()


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(request: Request) -> DashboardResponse:
    state = request.app.state.app_state
    symbols = await state.watchlist_repo.current(state.default_user_id, state.clock.now())

    quotes = []
    for symbol in symbols:
        raw = await state.live_state.get_quote(symbol)
        if not raw:
            continue
        quotes.append(
            QuoteModel(
                symbol=symbol,
                ltp=float(raw.get("ltp", 0)),
                change=0.0,
                change_pct=0.0,
                volume=int(raw.get("volume", 0)),
            )
        )

    return DashboardResponse(market_status=state.clock.market_session().value, quotes=quotes, seq=0)
