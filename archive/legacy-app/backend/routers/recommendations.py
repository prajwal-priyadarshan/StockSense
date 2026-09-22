from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import DailyScore

router = APIRouter()


def _latest_score_per_stock(db: Session) -> list[DailyScore]:
    scores = (
        db.query(DailyScore)
        .options(joinedload(DailyScore.stock))
        .order_by(DailyScore.stock_id, DailyScore.score_date.desc(), DailyScore.created_at.desc())
        .all()
    )
    latest_by_stock: dict[int, DailyScore] = {}
    for score in scores:
        if score.stock_id not in latest_by_stock:
            latest_by_stock[score.stock_id] = score
    return list(latest_by_stock.values())


@router.get("/top-picks")
def top_picks(limit: int = Query(5, ge=1, le=50), db: Session = Depends(get_db)):
    latest = _latest_score_per_stock(db)
    latest.sort(key=lambda score: score.score_1m, reverse=True)

    return [
        {
            "stock_symbol": score.stock.ticker if score.stock else None,
            "long_term_score": score.score_1m,
            "recommendation": score.decision,
            "confidence": score.confidence,
            "rationale": score.rationale,
        }
        for score in latest[:limit]
    ]
