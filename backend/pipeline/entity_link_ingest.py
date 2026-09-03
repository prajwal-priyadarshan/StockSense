from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from database import SessionLocal
from models import NewsArticle, NewsMention
from nlp.entity_linker import build_alias_index, link_article

logger = logging.getLogger(__name__)

_DEFAULT_BATCH_SIZE = 200


@dataclass
class LinkIngestReport:
    scanned: int = 0
    linked: int = 0  # articles that resolved to >=1 stock
    mentions_created: int = 0
    errors: list[str] = field(default_factory=list)


def _link_one(db: Session, article: NewsArticle, index) -> int:
    results = link_article(article.title, article.content or article.summary, index)
    created = 0
    for result in results:
        existing = (
            db.query(NewsMention)
            .filter(NewsMention.article_id == article.id, NewsMention.stock_id == result.stock_id)
            .first()
        )
        if existing is not None:
            existing.confidence = result.confidence
            existing.is_primary = result.is_primary
            existing.matched_via = result.matched_via
            existing.matched_text = result.matched_text
        else:
            db.add(
                NewsMention(
                    article_id=article.id,
                    stock_id=result.stock_id,
                    confidence=result.confidence,
                    is_primary=result.is_primary,
                    matched_via=result.matched_via,
                    matched_text=result.matched_text,
                )
            )
            created += 1
    article.linked_at = datetime.now(timezone.utc)
    return created


def link_pending_articles(limit: int = _DEFAULT_BATCH_SIZE) -> LinkIngestReport:
    """Entity-link every NewsArticle that hasn't been linked yet (ENHANCEMENT_PLAN.md
    §5). Idempotent and safe to re-run: an already-linked article is skipped,
    and re-linking one (should its aliases have changed) just upserts its
    NewsMention rows rather than duplicating them.
    """
    report = LinkIngestReport()
    db = SessionLocal()
    try:
        index = build_alias_index(db)
        if not index.entries:
            logger.warning("entity_link_ingest: no ticker aliases seeded yet, skipping")
            return report

        articles = (
            db.query(NewsArticle)
            .filter(NewsArticle.linked_at.is_(None))
            .order_by(NewsArticle.collected_at.asc())
            .limit(limit)
            .all()
        )
        report.scanned = len(articles)

        for article in articles:
            try:
                created = _link_one(db, article, index)
            except Exception as exc:  # a bad article should never sink the batch
                report.errors.append(f"article {article.id}: {exc}")
                logger.warning("entity_link_ingest: failed on article %s: %s", article.id, exc)
                continue
            report.mentions_created += created
            if created or db.query(NewsMention.id).filter(NewsMention.article_id == article.id).first():
                report.linked += 1

        db.commit()
    finally:
        db.close()

    logger.info(
        "entity_link_ingest: %d scanned, %d linked, %d mention(s) created, %d error(s)",
        report.scanned, report.linked, report.mentions_created, len(report.errors),
    )
    return report
