from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from auth import User, get_current_user
from data.price_fetcher import fetch_price_range
from database import get_db
from models import DailyScore, Stock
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


@router.get("/analyze/{stock_symbol}", summary="Run a fresh LLM analysis (sign-in required)")
def analyze_stock(stock_symbol: str, user: User = Depends(get_current_user)):
    """Score a ticker live.

    This is the expensive path - it hits yfinance, the news/sentiment fetchers
    and Groq on every call - so it sits behind Supabase Auth. Cached results
    are served publicly by /stocks/latest/{symbol}.
    """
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


@router.get("/latest/{stock_symbol}", summary="Latest stored analysis (public, no LLM call)")
def latest_analysis(stock_symbol: str, db: Session = Depends(get_db)):
    """Read the most recent stored score for a ticker.

    Same response shape as /analyze/{symbol} so the UI can render either one,
    but it only reads the database - no LLM, no market-data fetch, no quota.
    That is what makes it safe to leave public.
    """
    symbol = stock_symbol.upper()
    score = (
        db.query(DailyScore)
        .join(Stock)
        .options(joinedload(DailyScore.stock), joinedload(DailyScore.signal_snapshot))
        .filter(Stock.ticker == symbol)
        .order_by(DailyScore.score_date.desc(), DailyScore.created_at.desc())
        .first()
    )
    if score is None:
        raise HTTPException(
            status_code=404,
            detail=f"No stored analysis for {symbol} yet. Sign in and run a live analysis first.",
        )

    snapshot = score.signal_snapshot
    price = snapshot.current_price if snapshot else None

    return {
        "stock_data": {
            "symbol": score.stock.ticker,
            "name": score.stock.name,
            "exchange": score.stock.exchange,
            "sector": score.stock.sector,
            "current_price": price,
            "price": price,
        },
        "ai_score": {
            "score_1d": score.score_1d,
            "score_1w": score.score_1w,
            "score_1m": score.score_1m,
            "decision": score.decision,
            "confidence": score.confidence,
            "rationale": score.rationale,
        },
        "cached": True,
        "score_date": score.score_date.isoformat(),
    }
