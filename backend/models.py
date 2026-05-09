from __future__ import annotations

from datetime import datetime, date

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Float, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship

from database import Base


class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    exchange = Column(String(32), nullable=False)
    sector = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    daily_scores = relationship("DailyScore", back_populates="stock", cascade="all, delete-orphan")


class DailyScore(Base):
    __tablename__ = "daily_scores"
    __table_args__ = (UniqueConstraint("stock_id", "score_date", name="uq_stock_date"),)

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    score_date = Column(Date, nullable=False, index=True)
    score_1d = Column(Float, nullable=False)
    score_1w = Column(Float, nullable=False)
    score_1m = Column(Float, nullable=False)
    decision = Column(String(16), nullable=False)
    confidence = Column(String(16), nullable=False)
    rationale = Column(Text, nullable=False)
    raw_response = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    stock = relationship("Stock", back_populates="daily_scores")
    signal_snapshot = relationship("SignalSnapshot", back_populates="daily_score", uselist=False, cascade="all, delete-orphan")


class SignalSnapshot(Base):
    __tablename__ = "signal_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    daily_score_id = Column(Integer, ForeignKey("daily_scores.id"), nullable=False, index=True)
    rsi_14 = Column(Float, nullable=True)
    macd_signal = Column(Float, nullable=True)
    bb_position = Column(Float, nullable=True)
    sentiment_score = Column(Float, nullable=True)
    news_count = Column(Integer, nullable=True)
    pe_ratio = Column(Float, nullable=True)
    eps_ttm = Column(Float, nullable=True)
    current_price = Column(Float, nullable=True)
    volume_ratio = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    daily_score = relationship("DailyScore", back_populates="signal_snapshot")


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(255), nullable=False)
    url = Column(String(1024), unique=True, nullable=False, index=True)
    title = Column(String(512), nullable=False)
    published_at = Column(String(64), nullable=True)
    summary = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    collected_from = Column(String(32), nullable=False, default="rss")
    collected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
