"""Turn fetched RSS items into stored, chunked, embedded documents (PHASE-05 §6.2.1-6.2.3).

Dedup is by content hash, at the repository's `(source_name, content_hash)` unique index - an
item re-fetched on a later poll (RSS feeds repeat recent items every poll) is recognised and
skipped before it is ever chunked or embedded, which would otherwise waste work on every poll.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from stocksense_clock import Clock
from stocksense_data_access import ChunkRow, DocumentRow
from stocksense_documents import EMBEDDING_MODEL, chunk_text, content_hash, embed, tag_symbols

from stocksense_news_scout.rss import RssItem


class DocumentStore(Protocol):
    async def insert_document(self, row: DocumentRow) -> bool: ...

    async def insert_chunks(self, rows: list[ChunkRow]) -> None: ...


@dataclass(frozen=True)
class ScoutResult:
    fetched: int
    stored: int
    duplicates: int


def _document_id(source_name: str, item_content_hash: str) -> str:
    return hashlib.sha256(f"{source_name}|{item_content_hash}".encode()).hexdigest()[:32]


async def store_items(
    items: list[RssItem],
    *,
    repo: DocumentStore,
    source_name: str,
    clock: Clock,
    known_symbols: list[str] | None = None,
    source: str = "news",
    tag: Callable[[RssItem], list[str]] | None = None,
) -> ScoutResult:
    """Dedup, tag, chunk, embed and store every item. An item whose content already exists for
    `source_name` is skipped (counted as a duplicate, not an error) - RSS feeds routinely repeat
    recent items on every poll."""
    stored = 0
    duplicates = 0
    now: datetime = clock.now()
    for item in items:
        # A company files many announcements in identical words; each has its own attachment.
        body = f"{item.description}\n{item.link}" if source == "filings" else item.description
        chash = content_hash(item.title, body)
        document_id = _document_id(source_name, chash)
        raw_text = f"{item.title}\n\n{item.description}"
        symbols = tag(item) if tag else tag_symbols(raw_text, known_symbols or [])
        inserted = await repo.insert_document(
            DocumentRow(
                document_id=document_id,
                source=source,
                source_name=source_name,
                content_hash=chash,
                title=item.title,
                raw_text=raw_text,
                fetched_at=now,
                url=item.link or None,
                symbols=tuple(symbols),
                published_at=item.published_at,
            )
        )
        if not inserted:
            duplicates += 1
            continue
        chunks = chunk_text(raw_text)
        await repo.insert_chunks(
            [
                ChunkRow(
                    chunk_id=f"{document_id}-{i}",
                    document_id=document_id,
                    chunk_index=i,
                    chunk_text=chunk,
                    embedding_model=EMBEDDING_MODEL,
                    embedding=embed(chunk),
                )
                for i, chunk in enumerate(chunks)
            ]
        )
        stored += 1
    return ScoutResult(fetched=len(items), stored=stored, duplicates=duplicates)
