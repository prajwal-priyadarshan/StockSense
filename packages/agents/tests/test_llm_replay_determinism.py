"""PHASE-05 §6.1.8 / §16 (2026-10-13): "every call written ... so replays in deterministic mode
are served from recordings." `stocksense_llm_client`'s `CallRecorder`/`LLMGateway(replay=True)`
already prove this at the gateway level (`packages/llm_client/tests/test_gateway.py`). This test
proves the same thing one layer up, through an actual agent that feeds the belief pipeline
(`stocksense_agents.event_analyst.extract_events`) rather than a bare `LLMGateway.complete()`
call - the gap this closes is "the recording mechanism exists" versus "a real caller's output is
reproducible from a recording", which is what a deterministic replay session actually needs.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from stocksense_agents.event_analyst import extract_events
from stocksense_clock import ReplayClock
from stocksense_llm_client import CallRecorder, LLMGateway, LLMRequest, LLMResponse

DOCUMENT = (
    "Infosys Ltd announced today that it won a large multi-year outsourcing contract from a "
    "European client. The company said the deal is expected to contribute to revenue from the "
    "next quarter."
)
CANDIDATE_JSON = json.dumps(
    [
        {
            "claim": "Infosys won a large multi-year outsourcing contract",
            "event_type": "order_win",
            "direction": "positive",
            "severity_bucket": "strong",
            "horizons": [5, 20],
            "falsifier": "the contract is cancelled or disputed",
            "quotes": ["won a large multi-year outsourcing contract from a European client"],
        }
    ]
)


@dataclass
class _CountingProvider:
    reply: str
    calls: int = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        return LLMResponse(self.reply, request.model, 10, 10, 0.0)


def _gateway(provider: _CountingProvider, recorder: CallRecorder, *, replay: bool) -> LLMGateway:
    return LLMGateway(
        provider,
        clock=ReplayClock(datetime(2026, 10, 13, tzinfo=UTC)),
        daily_budget_usd=1.0,
        recorder=recorder,
        replay=replay,
    )


def test_extract_events_through_a_replayed_recording_reproduces_the_same_candidates(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        recorder = CallRecorder(tmp_path / "calls.jsonl")

        live_provider = _CountingProvider(CANDIDATE_JSON)
        live_gateway = _gateway(live_provider, recorder, replay=False)
        live_result = await extract_events(DOCUMENT, gateway=live_gateway, model="m")
        assert live_provider.calls == 1

        # A fresh gateway, loading the same recording file, with a provider that would fail the
        # test outright if it were ever actually called - proving the replayed answer came from
        # the recording, not a second live call.
        replay_provider = _CountingProvider("THIS SHOULD NEVER BE RETURNED")
        replay_gateway = _gateway(
            replay_provider, CallRecorder(tmp_path / "calls.jsonl"), replay=True
        )
        replayed_result = await extract_events(DOCUMENT, gateway=replay_gateway, model="m")

        assert replay_provider.calls == 0
        assert replayed_result.source == "llm"
        assert replayed_result.accepted == live_result.accepted
        assert replayed_result.rejected == live_result.rejected

    asyncio.run(run())


def test_a_document_never_recorded_fails_closed_rather_than_calling_the_model(
    tmp_path: Path,
) -> None:
    """Replay mode never falls back to a live call for an unrecorded input - it is "unavailable",
    the same as no model being configured, which is what fail-closed looks like from the agent's
    point of view."""

    async def run() -> None:
        recorder = CallRecorder(tmp_path / "calls.jsonl")
        provider = _CountingProvider("unused")
        replay_gateway = _gateway(provider, recorder, replay=True)

        result = await extract_events(
            "a document that was never recorded", gateway=replay_gateway, model="m"
        )

        assert provider.calls == 0
        assert result.source.startswith("unavailable:")

    asyncio.run(run())
