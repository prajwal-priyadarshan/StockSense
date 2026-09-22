from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/demo/analyze/{stock_symbol}")
async def demo_analyze(stock_symbol: str):
    """Mocked analysis so the frontend has something to render without a live backend."""
    symbol = stock_symbol.upper()
    return {
        "stock_data": {
            "symbol": symbol,
            "name": "Demo Company",
            "exchange": "NSE",
            "sector": "Technology",
            "price": 3456.78,
            "demo": True,
        },
        "ai_score": {
            "score_1d": 0.12,
            "score_1w": 0.34,
            "score_1m": 0.56,
            "decision": "hold",
            "confidence": "medium",
            "rationale": "Demo rationale: mixed technicals and neutral sentiment.",
        },
    }
