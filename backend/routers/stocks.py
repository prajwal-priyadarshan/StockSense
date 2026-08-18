from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from data.price_fetcher import fetch_price_range
from database import get_db
from models import Stock
from pipeline.runner import analyze_ticker

router = APIRouter()


@router.get("/")
def list_stocks(db: Session = Depends(get_db)):
    stocks = db.query(Stock).filter(Stock.is_active.is_(True)).order_by(Stock.ticker).all()
    return [
        {
            "symbol": stock.ticker,
            "name": stock.name,
            "exchange": stock.exchange,
            "sector": stock.sector,
        }
        for stock in stocks
    ]


@router.get("/analyze/{stock_symbol}")
def analyze_stock(stock_symbol: str):
    symbol = stock_symbol.upper()
    result = analyze_ticker(symbol)

    if result.get("error"):
        raise HTTPException(status_code=404, detail=f"Could not analyze {symbol}: {result['error']}")

    stock = result["stock"]
    context = result["context"]
    score = result["score"]

    return {
        "stock_data": {
            "symbol": stock["ticker"],
            "name": stock["name"],
            "exchange": stock["exchange"],
            "sector": stock["sector"],
            "current_price": context.get("current_price"),
            "price": context.get("current_price"),
        },
        "ai_score": {
            "score_1d": score.get("score_1d"),
            "score_1w": score.get("score_1w"),
            "score_1m": score.get("score_1m"),
            "decision": score.get("decision"),
            "confidence": score.get("confidence"),
            "rationale": score.get("rationale"),
        },
    }


@router.get("/prices/{stock_symbol}")
def get_prices(stock_symbol: str, days: int = Query(7, ge=1, le=365)):
    """Get historical OHLC prices for a stock."""
    symbol = stock_symbol.upper()
    prices = fetch_price_range(symbol, days=days)
    if not prices:
        raise HTTPException(status_code=404, detail="Could not fetch prices for this symbol")
    return {"symbol": symbol, "data": prices}
