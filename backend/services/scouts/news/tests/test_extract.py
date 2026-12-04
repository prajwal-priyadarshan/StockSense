import asyncio
import json
from datetime import UTC, datetime

import httpx
from stocksense_agents.prompts import load_prompt
from stocksense_clock import ReplayClock
from stocksense_data_access.news_repo import DocumentEvent, PendingDocument
from stocksense_llm_client import LLMGateway, LLMRequest, LLMResponse
from stocksense_news_scout.extract import extract_pending

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
CLOCK = ReplayClock(NOW, holidays=frozenset())
TEXT = "Infosys Limited\n\nInfosys has won a large order from a European bank."


def _event(quote: str) -> str:
    return json.dumps(
        [
            {
                "claim": "Infosys won an order",
                "event_type": "order_win",
                "direction": "positive",
                "severity_bucket": "strong",
                "horizons": [5],
                "falsifier": "the bank denies it",
                "quotes": [quote],
            }
        ]
    )


class _Provider:
    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies)
        self.calls = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        reply = self.replies[self.calls]
        self.calls += 1
        if isinstance(reply, Exception):
            raise reply
        return LLMResponse(reply, request.model, 10, 10, 0.0)


class _Repo:
    def __init__(self, *documents: PendingDocument) -> None:
        self.documents = list(documents)
        self.records: list[tuple[str, str, int]] = []
        self.events: list[DocumentEvent] = []

    async def pending_documents(self, prompt_id, prompt_version, *, limit, max_attempts):  # type: ignore[no-untyped-def]
        return self.documents[:limit]

    async def record_extraction(self, document_id, *, status, rejected, events, **_):  # type: ignore[no-untyped-def]
        self.records.append((document_id, status, len(rejected)))
        self.events.extend(events)


def _doc(name: str, text: str = TEXT) -> PendingDocument:
    return PendingDocument(name, "INFY", text, NOW)


def _run(repo: _Repo, provider: _Provider, limit: int = 20):  # type: ignore[no-untyped-def]
    gateway = LLMGateway(provider, clock=CLOCK, daily_budget_usd=0.0)
    return asyncio.run(extract_pending(repo, gateway=gateway, model="m", clock=CLOCK, limit=limit))


def test_a_quoted_event_is_stored_with_the_prompt_that_found_it() -> None:
    repo = _Repo(_doc("d1"))
    counts = _run(repo, _Provider(_event("won a large order from a European bank")))
    assert (counts.read, counts.events, counts.stopped) == (1, 1, None)
    (event,) = repo.events
    prompt = load_prompt("extract_event")
    assert (event.symbol, event.event_type, event.direction) == ("INFY", "order_win", "positive")
    assert (event.prompt_id, event.prompt_version, event.model) == (
        "extract_event",
        prompt.version,
        "m",
    )
    assert event.known_time == NOW


def test_an_invented_quote_stores_no_event_but_records_why() -> None:
    repo = _Repo(_doc("d1"))
    counts = _run(repo, _Provider(_event("Infosys doubled its profit")))
    assert (counts.read, counts.events, counts.rejected) == (1, 0, 1)
    assert repo.records == [("d1", "ok", 1)]


def test_a_reply_that_cannot_be_read_is_counted_against_that_document_only() -> None:
    repo = _Repo(_doc("d1"), _doc("d2", TEXT + " Again."))
    counts = _run(repo, _Provider("not json", "[]"))
    assert repo.records == [("d1", "unreadable", 0), ("d2", "ok", 0)]
    assert (counts.read, counts.unreadable) == (1, 1)


def test_a_provider_that_refuses_stops_the_run_and_leaves_the_rest_waiting() -> None:
    request = httpx.Request("POST", "https://example.com")
    limited = httpx.HTTPStatusError("429", request=request, response=httpx.Response(429))
    repo = _Repo(_doc("d1"), _doc("d2", TEXT + " Again."))
    provider = _Provider(limited)
    counts = _run(repo, provider)
    assert provider.calls == 1 and repo.records == []
    assert counts.stopped == "HTTPStatusError"


def test_without_a_model_nothing_is_marked_as_read() -> None:
    repo = _Repo(_doc("d1"))
    counts = asyncio.run(extract_pending(repo, gateway=None, model="", clock=CLOCK, limit=5))
    assert repo.records == [] and counts.stopped == "no model configured"
