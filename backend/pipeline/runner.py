from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from agent.scorer import score_stock
from database import SessionLocal
from models import DailyScore, SignalSnapshot, Stock
from signals.aggregator import build_signal_context


def _save_score(db: Session, stock: Stock, context: dict, scored: dict) -> DailyScore:
    today = date.today()
    existing = (
        db.query(DailyScore)
        .filter(DailyScore.stock_id == stock.id, DailyScore.score_date == today)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()

    daily_score = DailyScore(
        stock_id=stock.id,
        score_date=today,
        score_1d=scored["score_1d"],
        score_1w=scored["score_1w"],
        score_1m=scored["score_1m"],
        decision=scored["decision"],
        confidence=scored["confidence"],
        rationale=scored["rationale"],
        raw_response=scored.get("raw_response"),
    )
    db.add(daily_score)
    db.flush()

    snapshot = SignalSnapshot(
        daily_score_id=daily_score.id,
        rsi_14=context.get("rsi_14"),
        macd_signal=context.get("macd_histogram"),
        bb_position=context.get("bb_position"),
        sentiment_score=context.get("reddit_sentiment"),
        news_count=context.get("news_count"),
        pe_ratio=context.get("pe_ratio"),
        eps_ttm=context.get("eps_annual"),
        current_price=context.get("current_price"),
        volume_ratio=context.get("volume_ratio"),
    )
    db.add(snapshot)
    db.commit()
    db.refresh(daily_score)
    return daily_score


def run_pipeline(tickers: list[str] | None = None) -> list[dict]:
    db = SessionLocal()
    try:
        query = db.query(Stock).filter(Stock.is_active.is_(True))
        if tickers:
            query = query.filter(Stock.ticker.in_(tickers))
        stocks = query.all()

        results: list[dict] = []
        for stock in stocks:
            context = build_signal_context(stock.ticker)
            if context.get("error"):
                results.append({"ticker": stock.ticker, "error": context["error"]})
                continue
            scored = score_stock(stock.ticker, context)
            saved = _save_score(db, stock, context, scored)
            results.append({"ticker": stock.ticker, "score_id": saved.id, **scored})
        return results
    finally:
        db.close()
