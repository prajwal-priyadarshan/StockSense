"""The News and Filings agent: company events read out of announcements and news, each backed by
words quoted from the document.

Its evidence is context only. A likelihood ratio needs past cases of an event type and what
followed them, and collection has only just begun, so nothing here moves a belief yet."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Final

from stocksense_clock import IST

from stocksense_agents.base import (
    AgentReport,
    AnalysisContext,
    EvidenceItem,
    NewsEvent,
    SourceRef,
    no_data,
    stance_of,
)

# Event type: (what it is called, sessions after which it carries half its weight).
EVENT_KINDS: Final[dict[str, tuple[str, float]]] = {
    "earnings": ("Results", 10.0),
    "guidance": ("Guidance", 10.0),
    "order_win": ("Order win", 5.0),
    "regulatory_action": ("Regulatory action", 10.0),
    "management_change": ("Management change", 5.0),
    "pledge_change": ("Pledge change", 10.0),
    "m_and_a": ("Merger or acquisition", 10.0),
    "rating_change": ("Rating change", 5.0),
    "litigation": ("Litigation", 10.0),
    "other": ("Company event", 3.0),
}
DIRECTIONS: Final = {"positive": 1, "neutral": 0, "negative": -1}
HALF_LIVES_SHOWN: Final = 3.0
# Feeds not read for longer than this cannot vouch that nothing happened.
STALE_AFTER: Final = timedelta(days=3)


def _day(event: NewsEvent) -> date:
    return event.published_at.astimezone(IST).date()


class NewsAnalyst:
    name = "news"
    source = "news"
    title = "News & Filings Analyst"
    looks_at = "company announcements and news, quoted word for word"
    scored = False

    def analyse(self, context: AnalysisContext) -> AgentReport:
        feed = context.news
        if feed is None or feed.collected_through is None:
            return no_data(self.name, context, "no announcements or news have been collected")
        if feed.collected_through < context.as_of - STALE_AFTER:
            return no_data(
                self.name,
                context,
                f"announcements and news were last read on {feed.collected_through.isoformat()}",
            )
        evidence = self._evidence(context)
        if evidence:
            latest = evidence[0]
            count = f"{len(evidence)} company event{'s' if len(evidence) > 1 else ''}"
            summary = f"{count} still in effect. Latest, on {latest.day.isoformat()}: " + (
                latest.description
            )
        else:
            summary = f"No company events in effect in filings or news up to {context.as_of}."
        return AgentReport(
            self.name,
            context.symbol,
            context.as_of,
            "ok",
            stance_of(evidence),
            summary,
            evidence=evidence,
            data_through=min(feed.collected_through, context.as_of),
        )

    def _evidence(self, context: AnalysisContext) -> tuple[EvidenceItem, ...]:
        assert context.news is not None
        known = sorted(
            (
                e
                for e in context.news.events
                if e.symbol == context.symbol and _day(e) <= context.as_of
            ),
            key=lambda e: (e.published_at, e.event_id),
        )
        # One story told by several outlets, or one event quoted twice, counts once.
        stories: dict[tuple[str, str, str], list[NewsEvent]] = {}
        for event in known:
            stories.setdefault((event.story_id, event.event_type, event.direction), []).append(
                event
            )
        sessions = context.market.sessions(context.as_of)
        items = []
        for told in stories.values():
            first = told[0]
            day = _day(first)
            label, half_life = EVENT_KINDS.get(first.event_type, EVENT_KINDS["other"])
            age = sum(1 for s in sessions if s > day)
            if age > HALF_LIVES_SHOWN * half_life:
                continue
            strength = "strong" if any(e.severity == "strong" for e in told) else "weak"
            items.append(
                EvidenceItem(
                    evidence_key=f"event.{first.event_type}.{first.direction}:{strength}",
                    description=f"{label}: {first.claim}",
                    direction=DIRECTIONS.get(first.direction, 0),
                    strength=strength,  # type: ignore[arg-type]
                    half_life_sessions=half_life,
                    day=day,
                    age_sessions=age,
                    sources=_sources(told),
                )
            )
        return tuple(sorted(items, key=lambda i: (i.day, i.evidence_key), reverse=True))


def _sources(told: list[NewsEvent]) -> tuple[SourceRef, ...]:
    """Every document that told the story, once, with the words it was read from."""
    by_document: dict[str, SourceRef] = {}
    for event in told:
        by_document.setdefault(
            event.document_id,
            SourceRef("document", event.document_id, " ... ".join(event.quotes), event.url),
        )
    return tuple(by_document.values())
