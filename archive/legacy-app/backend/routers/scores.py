from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import DailyScore, Stock

router = APIRouter()


def _serialize(score: DailyScore) -> dict:
    return {
        "id": score.id,
        "stock_id": score.stock_id,
        "ticker": score.stock.ticker if score.stock else None,
        "score_date": score.score_date.isoformat(),
        "score_1d": score.score_1d,
        "score_1w": score.score_1w,
        "score_1m": score.score_1m,
        "decision": score.decision,
        "confidence": score.confidence,
        "rationale": score.rationale,
        "created_at": score.created_at.isoformat(),
    }


@router.get("/", summary="List latest AI scores")
def list_scores(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    scores = (
        db.query(DailyScore)
        .options(joinedload(DailyScore.stock))
        .order_by(DailyScore.score_date.desc(), DailyScore.created_at.desc())
        .limit(limit)
        .all()
    )
    return [_serialize(score) for score in scores]


@router.get("/{stock_symbol}", summary="Get a stock's latest AI score")
def get_score(stock_symbol: str, db: Session = Depends(get_db)):
    symbol = stock_symbol.upper()
    score = (
        db.query(DailyScore)
        .join(Stock)
        .options(joinedload(DailyScore.stock))
        .filter(Stock.ticker == symbol)
        .order_by(DailyScore.score_date.desc(), DailyScore.created_at.desc())
        .first()
    )
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    return _serialize(score)
