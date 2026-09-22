from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from data.news_fetcher import fetch_news
from database import get_db
from models import NewsArticle

router = APIRouter()


@router.get("/", summary="Get latest collected news")
def list_news(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    articles = db.query(NewsArticle).order_by(NewsArticle.collected_at.desc()).limit(limit).all()
    return [
        {
            "source": article.source,
            "title": article.title,
            "url": article.url,
            "summary": article.summary,
            "published_at": article.published_at.isoformat() if article.published_at else None,
            "collected_at": article.collected_at.isoformat(),
            "source_tier": article.source_tier,
            "corroboration": article.corroboration,
        }
        for article in articles
    ]


@router.get("/{stock_symbol}", summary="Get recent news headlines for a stock")
def news_for_stock(stock_symbol: str):
    symbol = stock_symbol.upper()
    return fetch_news(symbol)
