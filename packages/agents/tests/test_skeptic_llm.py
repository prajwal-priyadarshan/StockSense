import asyncio
import json
from dataclasses import dataclass

from stocksense_agents.skeptic_llm import critique_narrative
from stocksense_llm_client import LLMRequest, LLMResponse

FACTS = "F1: Re-rating is 61% likely over 5 sessions.\nF2: Range is 25% likely."
NARRATIVE = "Re-rating is 61% likely [F1]. Range is 25% likely [F2]."


@dataclass
class _ScriptedGateway:
    reply: str | Exception

    async def complete(self, request: LLMRequest) -> LLMResponse:
        if isinstance(self.reply, Exception):
            raise self.reply
        return LLMResponse(self.reply, request.model, 1, 1, 0.0)


def test_no_gateway_returns_unavailable_with_no_flags() -> None:
    result = asyncio.run(critique_narrative(NARRATIVE, FACTS, gateway=None, model="m"))
    assert result.source == "unavailable: no model configured"
    assert result.flags == ()


def test_flags_from_the_model_are_kept() -> None:
    gw = _ScriptedGateway(json.dumps(["Ignores the de-rate probability entirely."]))
    result = asyncio.run(
        critique_narrative(NARRATIVE, FACTS, gateway=gw, model="m")  # type: ignore[arg-type]
    )
    assert result.source == "llm"
    assert result.flags == ("Ignores the de-rate probability entirely.",)
    assert result.rejected == ()


def test_a_flag_containing_recommendation_language_is_dropped() -> None:
    gw = _ScriptedGateway(json.dumps(["You should buy this stock now."]))
    result = asyncio.run(
        critique_narrative(NARRATIVE, FACTS, gateway=gw, model="m")  # type: ignore[arg-type]
    )
    assert result.flags == ()
    assert result.rejected == ("You should buy this stock now.",)


def test_an_empty_list_is_a_valid_llm_result_with_no_flags() -> None:
    gw = _ScriptedGateway(json.dumps([]))
    result = asyncio.run(
        critique_narrative(NARRATIVE, FACTS, gateway=gw, model="m")  # type: ignore[arg-type]
    )
    assert result.source == "llm"
    assert result.flags == ()


def test_malformed_json_is_recorded_as_unavailable() -> None:
    gw = _ScriptedGateway("not json")
    result = asyncio.run(
        critique_narrative(NARRATIVE, FACTS, gateway=gw, model="m")  # type: ignore[arg-type]
    )
    assert result.flags == ()
    assert result.source.startswith("unavailable:")


def test_a_provider_failure_is_recorded_as_unavailable() -> None:
    gw = _ScriptedGateway(RuntimeError("network down"))
    result = asyncio.run(
        critique_narrative(NARRATIVE, FACTS, gateway=gw, model="m")  # type: ignore[arg-type]
    )
    assert result.flags == ()
    assert result.source == "unavailable: RuntimeError"
