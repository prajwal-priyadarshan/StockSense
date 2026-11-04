"""GET/PUT /v1/watchlist (TRD §7.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_schemas import WatchlistResponse, WatchlistUpdateRequest

router = APIRouter()


@router.get("/watchlist", response_model=WatchlistResponse)
async def get_watchlist(request: Request) -> WatchlistResponse:
    state = request.app.state.app_state
    symbols = await state.watchlist_repo.current(state.default_user_id, state.clock.now())
    return WatchlistResponse(symbols=symbols)


@router.put("/watchlist", response_model=WatchlistResponse)
async def put_watchlist(body: WatchlistUpdateRequest, request: Request) -> WatchlistResponse:
    state = request.app.state.app_state
    await state.watchlist_repo.set_watchlist(state.default_user_id, body.symbols, state.clock.now())
    return WatchlistResponse(symbols=body.symbols)
