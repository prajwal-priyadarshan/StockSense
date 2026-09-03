from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class StockBase(BaseModel):
    ticker: str
    name: str
    exchange: str
    sector: str | None = None
    is_active: bool = True


class StockRead(StockBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class DailyScoreRead(BaseModel):
    id: int
    stock_id: int
    score_date: date
    score_1d: float
    score_1w: float
    score_1m: float
    decision: str
    confidence: str
    rationale: str
    raw_response: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class SignalSnapshotRead(BaseModel):
    id: int
    daily_score_id: int
    rsi_14: float | None = None
    macd_signal: float | None = None
    bb_position: float | None = None
    sentiment_score: float | None = None
    news_count: int | None = None
    pe_ratio: float | None = None
    eps_ttm: float | None = None
    current_price: float | None = None
    volume_ratio: float | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class NewsArticleRead(BaseModel):
    id: int
    source: str
    url: str
    title: str
    published_at: datetime | None = None
    summary: str | None = None
    content: str | None = None
    collected_from: str
    collected_at: datetime
    source_tier: int
    corroboration: int

    class Config:
        from_attributes = True


class RunPipelineRequest(BaseModel):
    tickers: list[str] | None = Field(default=None, description="Optional subset of tickers to run")
