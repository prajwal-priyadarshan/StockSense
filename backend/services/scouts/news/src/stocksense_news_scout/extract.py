"""Read the stored documents for company events, one model call each.

A document is read once per prompt version. The free model tiers this project uses refuse calls
often, so a refusal ends the run and leaves the remaining documents waiting for the next one; a
reply that cannot be understood counts against that document only, and after a few of those it is
given up on."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Protocol

from stocksense_agents.event_analyst import EXTRACTION_PROMPT, EventCandidate, extract_events
from stocksense_clock import Clock
from stocksense_data_access.news_repo import DocumentEvent, PendingDocument
from stocksense_llm_client import LLMGateway

MAX_ATTEMPTS: Final = 3
# The ways a reply can fail to be the list of events asked for.
UNREADABLE: Final = frozenset(
    {"JSONDecodeError", "ValueError", "KeyError", "TypeError", "AttributeError"}
)


class ExtractionStore(Protocol):
    async def pending_documents(
        self, prompt_id: str, prompt_version: int, *, limit: int, max_attempts: int
    ) -> list[PendingDocument]: ...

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
    ) -> None: ...


@dataclass
class ExtractionCounts:
    read: int = 0
    events: int = 0
    rejected: int = 0
    unreadable: int = 0
    stopped: str | None = None  # why the run ended before the queue was empty

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _event(
    document: PendingDocument, candidate: EventCandidate, model: str, at: datetime
) -> DocumentEvent:
    identity = "|".join(
        (
            document.document_id,
            str(EXTRACTION_PROMPT.version),
            candidate.event_type,
            candidate.direction,
            *candidate.quotes,
        )
    )
    return DocumentEvent(
        event_id=hashlib.sha256(identity.encode()).hexdigest()[:32],
        document_id=document.document_id,
        symbol=document.symbol,
        event_type=candidate.event_type,
        direction=candidate.direction,
        severity=candidate.severity_bucket,
        horizons=candidate.horizons,
        claim=candidate.claim,
        falsifier=candidate.falsifier,
        quotes=candidate.quotes,
        prompt_id=EXTRACTION_PROMPT.prompt_id,
        prompt_version=EXTRACTION_PROMPT.version,
        model=model,
        known_time=at,
    )


async def extract_pending(
    repo: ExtractionStore,
    *,
    gateway: LLMGateway | None,
    model: str,
    clock: Clock,
    limit: int,
) -> ExtractionCounts:
    counts = ExtractionCounts()
    if gateway is None:
        counts.stopped = "no model configured"
        return counts
    prompt = EXTRACTION_PROMPT
    pending = await repo.pending_documents(
        prompt.prompt_id, prompt.version, limit=limit, max_attempts=MAX_ATTEMPTS
    )
    for document in pending:
        result = await extract_events(document.text, gateway=gateway, model=model)
        status = "ok"
        if result.source != "llm":
            reason = result.source.removeprefix("unavailable: ")
            if reason not in UNREADABLE:
                counts.stopped = reason
                break
            status = "unreadable"
        now = clock.now()
        events = [_event(document, c, model, now) for c in result.accepted]
        await repo.record_extraction(
            document.document_id,
            prompt_id=prompt.prompt_id,
            prompt_version=prompt.version,
            model=model,
            status=status,
            rejected=[{"claim": c.claim, "reason": why} for c, why in result.rejected],
            events=events,
            at=now,
        )
        if status == "unreadable":
            counts.unreadable += 1
            continue
        counts.read += 1
        counts.events += len(events)
        counts.rejected += len(result.rejected)
    return counts
