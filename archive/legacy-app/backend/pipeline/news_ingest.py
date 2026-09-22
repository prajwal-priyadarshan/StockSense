from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from data import dedup
from data.news_crawler import RawArticle, SourceFetchRequest, SourceFetchResult, fetch_sources
from data.news_sources import NewsSource, get_source, ingestible_sources
from database import SessionLocal
from models import NewsArticle, NewsArticleSource, SourceState

logger = logging.getLogger(__name__)

_NEAR_DUP_WINDOW_HOURS = 48


@dataclass
class SourceIngestStats:
    source_key: str
    fetched: int = 0
    new: int = 0
    duplicate: int = 0
    skipped: bool = False  # polled too recently (poll_minutes) or not_modified (304)
    failed: bool = False
    error: str | None = None


@dataclass
class IngestReport:
    started_at: datetime
    finished_at: datetime | None = None
    sources: list[SourceIngestStats] = field(default_factory=list)

    @property
    def total_fetched(self) -> int:
        return sum(s.fetched for s in self.sources)

    @property
    def total_new(self) -> int:
        return sum(s.new for s in self.sources)

    @property
    def total_duplicate(self) -> int:
        return sum(s.duplicate for s in self.sources)


def _get_or_create_state(db: Session, source_key: str) -> SourceState:
    state = db.query(SourceState).filter(SourceState.source_key == source_key).first()
    if state is None:
        state = SourceState(source_key=source_key)
        db.add(state)
        db.flush()
    return state


def _due(state: SourceState, source: NewsSource, force: bool) -> bool:
    if force or state.last_polled_at is None:
        return True
    elapsed = datetime.now(timezone.utc) - state.last_polled_at
    return elapsed >= timedelta(minutes=source.poll_minutes)


def _attach_source(db: Session, article: NewsArticle, raw: RawArticle) -> None:
    link = (
        db.query(NewsArticleSource)
        .filter(NewsArticleSource.article_id == article.id, NewsArticleSource.source_key == raw.source_key)
        .first()
    )
    if link is None:
        db.add(NewsArticleSource(article_id=article.id, source_key=raw.source_key, url=raw.url))
        article.corroboration = (article.corroboration or 1) + 1
        # See the matching flush() in _persist_article: autoflush is off, so
        # a second near-dup from this same source later in the batch needs
        # this link visible to the query above, not just pending.
        db.flush()
    if raw.source_tier < (article.source_tier or 3):
        article.source_tier = raw.source_tier


def _persist_article(db: Session, raw: RawArticle) -> bool:
    """Insert `raw` as a new NewsArticle, or attach it to an existing one as
    corroboration. Returns True for a genuinely new article."""
    norm_url = dedup.normalize_url(raw.url)

    existing = db.query(NewsArticle).filter(NewsArticle.url == norm_url).first()
    if existing is not None:
        _attach_source(db, existing, raw)
        return False

    fingerprint = dedup.content_fingerprint(raw.title, raw.content)
    if fingerprint:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=_NEAR_DUP_WINDOW_HOURS)
        candidates = (
            db.query(NewsArticle)
            .filter(NewsArticle.collected_at >= cutoff, NewsArticle.content_hash.isnot(None))
            .all()
        )
        for candidate in candidates:
            if dedup.is_near_duplicate(fingerprint, candidate.content_hash):
                _attach_source(db, candidate, raw)
                return False

    registry_source = get_source(raw.source_key)
    article = NewsArticle(
        source=raw.source_name,
        url=norm_url,
        title=raw.title[:512],
        published_at=raw.published_at,
        summary=raw.summary,
        content=raw.content,
        collected_from=registry_source.kind if registry_source else "rss",
        content_hash=fingerprint or None,
        source_key=raw.source_key,
        source_tier=raw.source_tier,
        corroboration=1,
    )
    db.add(article)
    db.flush()
    db.add(NewsArticleSource(article_id=article.id, source_key=raw.source_key, url=raw.url))
    # SessionLocal runs autoflush=False (database.py), so without this a
    # later near-duplicate from the *same* source later in this batch won't
    # see the link just added above and will try to insert a second one,
    # tripping the uq_article_source constraint.
    db.flush()
    return True


def _apply_result(db: Session, source: NewsSource, state: SourceState, result: SourceFetchResult) -> SourceIngestStats:
    stats = SourceIngestStats(source_key=source.key)
    now = datetime.now(timezone.utc)
    state.last_polled_at = now

    if result.error:
        stats.failed = True
        stats.error = result.error
        state.last_error = result.error
        state.consecutive_failures = (state.consecutive_failures or 0) + 1
        logger.warning("news_ingest: source '%s' failed: %s", source.key, result.error)
        return stats

    if result.not_modified:
        stats.skipped = True
        state.last_success_at = now
        state.consecutive_failures = 0
        return stats

    state.etag = result.etag
    state.last_modified = result.last_modified
    state.last_success_at = now
    state.last_error = None
    state.consecutive_failures = 0

    stats.fetched = len(result.articles)
    for raw in result.articles:
        if _persist_article(db, raw):
            stats.new += 1
        else:
            stats.duplicate += 1
    return stats


def ingest_news(source_keys: list[str] | None = None, force: bool = False) -> IngestReport:
    """Crawl every implemented registry source once (ENHANCEMENT_PLAN.md §4.6).

    Idempotent: re-running never duplicates an article (dedup.py handles
    exact + near-duplicate collisions), and a dead/blocked source is logged
    and skipped rather than raising into the caller.
    """
    report = IngestReport(started_at=datetime.now(timezone.utc))
    db = SessionLocal()
    try:
        sources = ingestible_sources(source_keys)
        states = {source.key: _get_or_create_state(db, source.key) for source in sources}

        due_sources = [s for s in sources if _due(states[s.key], s, force)]
        skipped_sources = [s for s in sources if s not in due_sources]
        for source in skipped_sources:
            report.sources.append(SourceIngestStats(source_key=source.key, skipped=True))

        requests = [
            SourceFetchRequest(source=source, etag=states[source.key].etag, last_modified=states[source.key].last_modified)
            for source in due_sources
        ]
        results = fetch_sources(requests)
        results_by_key = {r.source_key: r for r in results}

        for source in due_sources:
            result = results_by_key.get(source.key)
            if result is None:
                continue
            stats = _apply_result(db, source, states[source.key], result)
            report.sources.append(stats)

        db.commit()
    finally:
        db.close()

    report.finished_at = datetime.now(timezone.utc)
    logger.info(
        "news_ingest: %d fetched, %d new, %d duplicate across %d source(s)",
        report.total_fetched, report.total_new, report.total_duplicate, len(report.sources),
    )
    return report
