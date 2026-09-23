"""GET /v1/stocks/{symbol} - quote + bars only in Phase 02's scope (TRD §7.1; evidence, beliefs
and track record are added by later phases).
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request
from stocksense_domain import Symbol
from stocksense_schemas import BarModel, QuoteModel, StockPageResponse

router = APIRouter()


@router.get("/stocks/{symbol}", response_model=StockPageResponse)
async def get_stock_page(symbol: str, request: Request) -> StockPageResponse:
    state = request.app.state.app_state
    normalised = symbol.upper()

    raw_quote = await state.live_state.get_quote(normalised)
    if not raw_quote:
        raise HTTPException(status_code=404, detail=f"no live quote for {normalised}")

    now = state.clock.now()
    bars = await state.bars_repo.read_bars("1m", Symbol(normalised), now - timedelta(hours=1), now)

    return StockPageResponse(
        symbol=normalised,
        quote=QuoteModel(
            symbol=normalised,
            ltp=float(raw_quote.get("ltp", 0)),
            change=0.0,
            change_pct=0.0,
            volume=int(raw_quote.get("volume", 0)),
        ),
        bars_1m=[
            BarModel(
                bar_start=bar.bar_start,
                bar_end=bar.bar_end,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
                vwap=bar.vwap,
                is_final=bar.is_final,
            )
            for bar in bars
        ],
    )
