"""GET/PUT /v1/watchlist (TRD §7.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_quotas import Dimension
from stocksense_schemas import WatchlistResponse, WatchlistUpdateRequest

from stocksense_gateway.auth import require_writer
from stocksense_gateway.auth import tenant_of as ctx_of
from stocksense_gateway.quota import ensure_room

router = APIRouter()


@router.get("/watchlist", response_model=WatchlistResponse)
async def get_watchlist(request: Request) -> WatchlistResponse:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    symbols = await state.watchlist_repo.current(ctx, ctx.user_id, state.clock.now())
    return WatchlistResponse(symbols=symbols)


@router.put("/watchlist", response_model=WatchlistResponse)
async def put_watchlist(body: WatchlistUpdateRequest, request: Request) -> WatchlistResponse:
    state = request.app.state.app_state
    ctx = require_writer(request)
    ensure_room(request, ctx, Dimension.SYMBOLS_WATCHED, len(set(body.symbols)))
    await state.watchlist_repo.set_watchlist(ctx, ctx.user_id, body.symbols, state.clock.now())
    return WatchlistResponse(symbols=body.symbols)
