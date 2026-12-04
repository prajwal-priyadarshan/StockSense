"""Read every configured feed once: keep the raw page, then store the documents about companies in
the universe. A feed that fails is reported, left alone for a while, and never stops the others."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from stocksense_clock import Clock
from stocksense_data_access.news_repo import FeedHealth, StoryDocument
from stocksense_documents.clustering import StoryItem, cluster_stories
from stocksense_documents.companies import CompanyNames
from stocksense_documents.tagging import AMBIGUOUS_TICKERS, tag_symbols

from stocksense_news_scout.rss import RssItem, parse_rss
from stocksense_news_scout.scout import DocumentStore, store_items
from stocksense_news_scout.sources import FeedSource, retry_after

Fetch = Callable[[str], Awaitable[str]]


class FeedStore(Protocol):
    async def health(self, source_name: str) -> FeedHealth | None: ...

    async def save_health(self, health: FeedHealth) -> None: ...

    async def save_payload(self, source_name: str, body: str, fetched_at: datetime) -> None: ...


class StoryStore(Protocol):
    async def story_documents(self, since: datetime) -> list[StoryDocument]: ...

    async def assign_stories(self, assignment: dict[str, str]) -> None: ...


@dataclass(frozen=True)
class FeedResult:
    name: str
    status: Literal["ok", "failed", "waiting"]
    fetched: int = 0
    stored: int = 0
    duplicates: int = 0
    unrelated: int = 0
    error: str | None = None


def _tags(kind: str, names: CompanyNames) -> Callable[[RssItem], list[str]]:
    def filing(item: RssItem) -> list[str]:
        symbol = names.filer(item.title)
        return [symbol] if symbol else []

    def news(item: RssItem) -> list[str]:
        text = f"{item.title}\n{item.description}"
        tickers = [s for s in tag_symbols(text, names.symbols) if s not in AMBIGUOUS_TICKERS]
        return sorted({*tickers, *names.mentioned(text)})

    return filing if kind == "filings" else news


async def ingest_feeds(
    sources: Sequence[FeedSource],
    *,
    fetch: Fetch,
    documents: DocumentStore,
    feeds: FeedStore,
    names: CompanyNames,
    clock: Clock,
) -> list[FeedResult]:
    results = []
    for source in sources:
        now = clock.now()
        before = await feeds.health(source.name)
        if before and before.next_attempt_at and before.next_attempt_at > now:
            results.append(FeedResult(source.name, "waiting", error=before.last_error))
            continue
        try:
            page = await fetch(source.url)
            await feeds.save_payload(source.name, page, now)
            items = parse_rss(page)
        except Exception as error:  # noqa: BLE001 - recorded against the feed, never raised
            failures = (before.consecutive_failures if before else 0) + 1
            detail = f"{type(error).__name__}: {error}"[:500]
            await feeds.save_health(
                FeedHealth(
                    source.name,
                    now,
                    before.last_success_at if before else None,
                    failures,
                    retry_after(failures, now),
                    detail,
                )
            )
            results.append(FeedResult(source.name, "failed", error=detail))
            continue
        tag = _tags(source.kind, names)
        related = [item for item in items if tag(item)]
        stored = await store_items(
            related,
            repo=documents,
            source=source.kind,
            source_name=source.name,
            tag=tag,
            clock=clock,
        )
        await feeds.save_health(FeedHealth(source.name, now, now))
        results.append(
            FeedResult(
                source.name,
                "ok",
                fetched=len(items),
                stored=stored.stored,
                duplicates=stored.duplicates,
                unrelated=len(items) - len(related),
            )
        )
    return results


async def cluster_recent(
    repo: StoryStore, *, since: datetime, embed: Callable[[str], list[float]]
) -> int:
    """Group recent news documents into stories, so one story repeated counts about once. A
    document joining a story that already has an id takes that id."""
    documents = await repo.story_documents(since)
    items = [
        StoryItem(d.document_id, d.source_name, d.published_at, embed(d.text), frozenset(d.symbols))
        for d in documents
    ]
    assignment = cluster_stories(items)
    existing: dict[str, str] = {}
    for d in sorted(documents, key=lambda d: (d.published_at, d.document_id)):
        if d.story_cluster_id:
            existing.setdefault(assignment[d.document_id], d.story_cluster_id)
    new = {
        d.document_id: existing.get(assignment[d.document_id], assignment[d.document_id])
        for d in documents
        if not d.story_cluster_id
    }
    await repo.assign_stories(new)
    return len(new)
