import asyncio
from pathlib import Path

import pytest
from stocksense_clock import LiveClock
from stocksense_llm_client import LLMGateway, LLMRequest, LLMResponse, recorder_for


class _Model:
    def __init__(self) -> None:
        self.calls = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        return LLMResponse("an answer", request.model, 1, 1, 0.0)


def test_a_recorded_answer_replays_without_calling_the_model(tmp_path: Path) -> None:
    path = str(tmp_path / "calls.jsonl")
    model = _Model()
    request = LLMRequest(system="s", user="u", model="m")

    def gateway(replay: bool) -> LLMGateway:
        return LLMGateway(
            model,
            clock=LiveClock(),
            daily_budget_usd=0.0,
            recorder=recorder_for(path),
            replay=replay,
        )

    asyncio.run(gateway(False).complete(request))
    replayed = asyncio.run(gateway(True).complete(request))
    assert replayed.text == "an answer" and replayed.cached and model.calls == 1
    with pytest.raises(LookupError, match="no recorded response"):
        asyncio.run(gateway(True).complete(LLMRequest(system="s", user="new", model="m")))


def test_no_path_means_nothing_is_recorded() -> None:
    assert recorder_for(None) is None
