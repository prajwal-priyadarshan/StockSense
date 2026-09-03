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
    # Proper datetime (ENHANCEMENT_PLAN.md §4.5) - this used to be a raw
    # String(64) copied straight from whatever each feed sent. The Phase 1
    # migration backfills existing rows with dateutil before swapping the
    # column type, so don't hand-edit this without going through Alembic.
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)
    summary = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    collected_from = Column(String(32), nullable=False, default="rss")
    collected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # --- Phase 1 additions (ENHANCEMENT_PLAN.md §4.5) ---
    content_hash = Column(String(64), index=True, nullable=True)  # SimHash hex, near-dup detection
    source_key = Column(String(64), index=True, nullable=True)  # -> data/news_sources.py registry key
    source_tier = Column(Integer, nullable=False, default=3)  # 1 = wire/exchange, 2 = major outlet, 3 = aggregator
    language = Column(String(8), nullable=False, default="en")
    processed_at = Column(DateTime(timezone=True), nullable=True, index=True)  # set once Phase 3 enrichment runs
    corroboration = Column(Integer, nullable=False, default=1)  # distinct sources carrying this story

    # --- Phase 2 addition (ENHANCEMENT_PLAN.md §5) ---
    linked_at = Column(DateTime(timezone=True), nullable=True, index=True)  # set once entity linking has run

    sources = relationship("NewsArticleSource", back_populates="article", cascade="all, delete-orphan")
    mentions = relationship("NewsMention", back_populates="article", cascade="all, delete-orphan")


class NewsArticleSource(Base):
    """One distinct source that has carried a given article.

    A near-duplicate (same story, different outlet) attaches here instead of
    inserting a second NewsArticle row - see the dedup pass in
    pipeline/news_ingest.py. Row count for an article == its corroboration.
    """

    __tablename__ = "news_article_sources"
    __table_args__ = (UniqueConstraint("article_id", "source_key", name="uq_article_source"),)

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("news_articles.id"), nullable=False, index=True)
    source_key = Column(String(64), nullable=False)
    url = Column(String(1024), nullable=False)
    seen_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    article = relationship("NewsArticle", back_populates="sources")


class SourceState(Base):
    """Per-source crawl bookkeeping: conditional-GET caching and health.

    One row per data/news_sources.py registry key. Lets repeat polls send
    If-None-Match/If-Modified-Since (cheap 304s) and lets a dead source be
    logged and skipped instead of silently retried forever.
    """

    __tablename__ = "source_state"

    id = Column(Integer, primary_key=True, index=True)
    source_key = Column(String(64), unique=True, nullable=False, index=True)
    etag = Column(String(255), nullable=True)
    last_modified = Column(String(255), nullable=True)
    last_polled_at = Column(DateTime(timezone=True), nullable=True)
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    consecutive_failures = Column(Integer, nullable=False, default=0)


class DiscoverySignal(Base):
    """A row from a screener-style source (§4.8): gainers/losers, 52w
    high/low, most-active, analyst rating changes. Cheap to produce (no LLM),
    and the on-ramp that gets a ticker into `stocks` before any article ever
    mentions it by name.
    """

    __tablename__ = "discovery_signals"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    source_key = Column(String(64), nullable=False, index=True)
    signal_type = Column(String(32), nullable=False)
    # "TOP_GAINER" | "TOP_LOSER" | "52W_HIGH" | "52W_LOW" | "MOST_ACTIVE"
    # | "ANALYST_UPGRADE" | "ANALYST_DOWNGRADE"
    rank = Column(Integer, nullable=True)
    value = Column(Float, nullable=True)
    detected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class TickerAlias(Base):
    """A name/spelling variant that the entity linker (§5.2) can match against
    a `Stock`. Seeded from `data/ticker_registry.py` for the tracked universe;
    grows without a code change as new tickers get on-ramped (§4.8, §5.1).
    """

    __tablename__ = "ticker_aliases"
    __table_args__ = (UniqueConstraint("stock_id", "alias", name="uq_stock_alias"),)

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    alias = Column(String(255), nullable=False, index=True)
    alias_type = Column(String(16), nullable=False)  # "legal_name" | "common" | "brand" | "ticker" | "abbrev"
    # True for a name that collides with another company/meaning (e.g. "ITC",
    # "Reliance", "SBI") - always escalate these to tier-3 LLM disambiguation
    # rather than trusting an exact/fuzzy match on their own (§5.2).
    is_ambiguous = Column(Boolean, nullable=False, default=False)

    stock = relationship("Stock")


class NewsMention(Base):
    """One (article, stock) link the entity linker produced (§5.3)."""

    __tablename__ = "news_mentions"
    __table_args__ = (UniqueConstraint("article_id", "stock_id", name="uq_article_stock_mention"),)

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("news_articles.id"), nullable=False, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    # Primary subject vs. merely quoted/referenced - only primary mentions
    # should move a basket downstream (§5.2's "load-bearing" flag).
    is_primary = Column(Boolean, nullable=False, default=False)
    matched_via = Column(String(16), nullable=False)  # "exact" | "fuzzy" | "llm"
    matched_text = Column(String(255), nullable=True)  # literal matched span - audit trail
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    article = relationship("NewsArticle", back_populates="mentions")
    stock = relationship("Stock")
