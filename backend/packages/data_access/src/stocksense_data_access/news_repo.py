"""Filings and news beyond the documents themselves (migration 0035): feed payloads and health,
story clusters, which documents have been read for events, and the events found. Shared market
data."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class FeedHealth:
    source_name: str
    last_attempt_at: datetime
    last_success_at: datetime | None = None
    consecutive_failures: int = 0
    next_attempt_at: datetime | None = None
    last_error: str | None = None


@dataclass(frozen=True)
class StoryDocument:
    document_id: str
    source_name: str
    published_at: datetime
    text: str
    symbols: tuple[str, ...]
    story_cluster_id: str | None


@dataclass(frozen=True)
class PendingDocument:
    document_id: str
    symbol: str
    text: str
    published_at: datetime


@dataclass(frozen=True)
class DocumentEvent:
    event_id: str
    document_id: str
    symbol: str
    event_type: str
    direction: str
    severity: str
    horizons: tuple[int, ...]
    claim: str
    falsifier: str
    quotes: tuple[str, ...]
    prompt_id: str
    prompt_version: int
    model: str
    known_time: datetime


@dataclass(frozen=True)
class StoredEvent:
    """An event with what the document it came from says about itself."""

    event_id: str
    document_id: str
    symbol: str
    event_type: str
    direction: str
    severity: str
    claim: str
    quotes: tuple[str, ...]
    published_at: datetime
    story_id: str
    source_name: str
    url: str | None


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


class NewsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save_payload(self, source_name: str, body: str, fetched_at: datetime) -> None:
        digest = hashlib.sha256(body.encode()).hexdigest()
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO docs.feed_payloads (source_name, payload_hash, fetched_at, body) "
                "VALUES ($1,$2,$3,$4) ON CONFLICT (source_name, payload_hash) DO NOTHING",
                source_name,
                digest,
                fetched_at,
                body,
            )

    async def health(self, source_name: str) -> FeedHealth | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT source_name, last_attempt_at, last_success_at, consecutive_failures, "
                "next_attempt_at, last_error FROM docs.feed_health WHERE source_name = $1",
                source_name,
            )
        return FeedHealth(**dict(row)) if row else None

    async def save_health(self, health: FeedHealth) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO docs.feed_health (source_name, last_attempt_at, last_success_at, "
                "consecutive_failures, next_attempt_at, last_error) VALUES ($1,$2,$3,$4,$5,$6) "
                "ON CONFLICT (source_name) DO UPDATE SET last_attempt_at = $2, "
                "last_success_at = $3, consecutive_failures = $4, next_attempt_at = $5, "
                "last_error = $6",
                health.source_name,
                health.last_attempt_at,
                health.last_success_at,
                health.consecutive_failures,
                health.next_attempt_at,
                health.last_error,
            )

    async def collected_through(self) -> datetime | None:
        """When a feed was last read successfully: what "no news" can be trusted up to."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow("SELECT max(last_success_at) AS at FROM docs.feed_health")
        return row["at"] if row else None

    async def story_documents(self, since: datetime) -> list[StoryDocument]:
        """News documents recent enough to be repeats of one another. Filings are left out: each
        is its own announcement, however alike their wording."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT document_id, source_name, coalesce(published_at, fetched_at) AS "
                "published_at, raw_text AS text, symbols, story_cluster_id FROM docs.documents "
                "WHERE source = 'news' AND coalesce(published_at, fetched_at) >= $1",
                since,
            )
        return [StoryDocument(**{**dict(r), "symbols": tuple(r["symbols"])}) for r in rows]

    async def assign_stories(self, assignment: Mapping[str, str]) -> None:
        if not assignment:
            return
        async with self._pool.connection() as conn:
            await conn.executemany(
                "UPDATE docs.documents SET story_cluster_id = $2 "
                "WHERE document_id = $1 AND story_cluster_id IS NULL",
                list(assignment.items()),
            )

    async def pending_documents(
        self, prompt_id: str, prompt_version: int, *, limit: int, max_attempts: int
    ) -> list[PendingDocument]:
        """Documents about exactly one company that this prompt has not yet read, newest first.
        One about several is left unread: a claim in it cannot safely be pinned on any of them."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT d.document_id, d.symbols[1] AS symbol, d.raw_text AS text, "
                "coalesce(d.published_at, d.fetched_at) AS published_at FROM docs.documents d "
                "LEFT JOIN docs.extractions x ON x.document_id = d.document_id "
                "AND x.prompt_id = $1 AND x.prompt_version = $2 "
                "WHERE cardinality(d.symbols) = 1 AND (x.document_id IS NULL "
                "OR (x.status = 'unreadable' AND x.attempts < $3)) "
                "ORDER BY coalesce(d.published_at, d.fetched_at) DESC, d.document_id LIMIT $4",
                prompt_id,
                prompt_version,
                max_attempts,
                limit,
            )
        return [PendingDocument(**dict(r)) for r in rows]

    async def record_extraction(
        self,
        document_id: str,
        *,
        prompt_id: str,
        prompt_version: int,
        model: str,
        status: str,
        rejected: Sequence[Mapping[str, str]],
        events: Sequence[DocumentEvent],
        at: datetime,
    ) -> None:
        async with self._pool.transaction() as conn:
            await conn.execute(
                "INSERT INTO docs.extractions (document_id, prompt_id, prompt_version, model, "
                "status, rejected, extracted_at) VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7) "
                "ON CONFLICT (document_id, prompt_id, prompt_version) DO UPDATE SET model = $4, "
                "status = $5, rejected = $6::jsonb, extracted_at = $7, "
                "attempts = docs.extractions.attempts + 1",
                document_id,
                prompt_id,
                prompt_version,
                model,
                status,
                json.dumps(list(rejected)),
                at,
            )
            if events:
                await conn.executemany(
                    "INSERT INTO docs.document_events (event_id, document_id, symbol, "
                    "event_type, direction, severity, horizons, claim, falsifier, quotes, "
                    "prompt_id, prompt_version, model, known_time) VALUES "
                    "($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11,$12,$13,$14) "
                    "ON CONFLICT (event_id) DO NOTHING",
                    [
                        (
                            e.event_id,
                            e.document_id,
                            e.symbol,
                            e.event_type,
                            e.direction,
                            e.severity,
                            list(e.horizons),
                            e.claim,
                            e.falsifier,
                            json.dumps(list(e.quotes)),
                            e.prompt_id,
                            e.prompt_version,
                            e.model,
                            e.known_time,
                        )
                        for e in events
                    ],
                )

    async def events_published_since(
        self, since: datetime, symbol: str | None = None
    ) -> list[StoredEvent]:
        """Events from documents published on or after `since`. Where a document has been read by
        more than one prompt version, only the newest reading counts."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT e.event_id, e.document_id, e.symbol, e.event_type, e.direction, "
                "e.severity, e.claim, e.quotes, "
                "coalesce(d.published_at, d.fetched_at) AS published_at, "
                "coalesce(d.story_cluster_id, d.document_id) AS story_id, d.source_name, d.url "
                "FROM docs.document_events e JOIN docs.documents d USING (document_id) "
                "WHERE coalesce(d.published_at, d.fetched_at) >= $1 "
                "AND ($2::text IS NULL OR e.symbol = $2) "
                "AND e.prompt_version = (SELECT max(x.prompt_version) FROM docs.extractions x "
                "WHERE x.document_id = e.document_id AND x.prompt_id = e.prompt_id "
                "AND x.status = 'ok') "
                "ORDER BY published_at, e.event_id",
                since,
                symbol,
            )
        return [StoredEvent(**{**dict(r), "quotes": tuple(_json(r["quotes"]))}) for r in rows]
