import asyncio
import json
from dataclasses import dataclass

from stocksense_agents.event_analyst import extract_events
from stocksense_llm_client import LLMRequest, LLMResponse

DOCUMENT = (
    "Infosys Ltd announced today that it won a large multi-year outsourcing contract from a "
    "European client. The company said the deal is expected to contribute to revenue from the "
    "next quarter."
)


@dataclass
class _ScriptedGateway:
    reply: str | Exception

    async def complete(self, request: LLMRequest) -> LLMResponse:
        if isinstance(self.reply, Exception):
            raise self.reply
        return LLMResponse(self.reply, request.model, 1, 1, 0.0)


def _candidate(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "claim": "Infosys won a large multi-year outsourcing contract",
        "event_type": "order_win",
        "direction": "positive",
        "severity_bucket": "strong",
        "horizons": [5, 20],
        "falsifier": "the contract is cancelled or disputed",
        "quotes": ["won a large multi-year outsourcing contract from a European client"],
    }
    base.update(overrides)
    return base


def test_no_gateway_returns_unavailable_with_no_candidates() -> None:
    result = asyncio.run(extract_events(DOCUMENT, gateway=None, model="m"))
    assert result.source == "unavailable: no model configured"
    assert result.accepted == ()


def test_a_valid_candidate_with_a_verbatim_quote_is_accepted() -> None:
    gw = _ScriptedGateway(json.dumps([_candidate()]))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.source == "llm"
    assert len(result.accepted) == 1
    assert result.accepted[0].event_type == "order_win"
    assert result.accepted[0].horizons == (5, 20)
    assert result.rejected == ()


def test_a_fabricated_quote_is_rejected() -> None:
    bad = _candidate(quotes=["Infosys will definitely double its stock price next quarter"])
    gw = _ScriptedGateway(json.dumps([bad]))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.accepted == ()
    assert len(result.rejected) == 1
    assert "quote_mismatch" in result.rejected[0][1]


def test_an_unknown_event_type_is_rejected() -> None:
    bad = _candidate(event_type="rumour")
    gw = _ScriptedGateway(json.dumps([bad]))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.accepted == ()
    assert "unknown event_type" in result.rejected[0][1]


def test_an_invalid_horizon_is_dropped_and_an_empty_horizons_list_rejects_the_candidate() -> None:
    bad = _candidate(horizons=[3, 7])  # neither is a valid horizon
    gw = _ScriptedGateway(json.dumps([bad]))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.accepted == ()
    assert "no valid horizon" in result.rejected[0][1]


def test_malformed_json_from_the_model_yields_no_candidates_and_is_recorded() -> None:
    gw = _ScriptedGateway("not json at all")
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.accepted == ()
    assert result.source.startswith("unavailable:")


def test_a_non_list_json_payload_is_treated_as_a_failure() -> None:
    gw = _ScriptedGateway(json.dumps({"claim": "not wrapped in a list"}))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.accepted == ()
    assert result.source.startswith("unavailable:")


def test_an_empty_list_from_the_model_is_a_valid_llm_result_with_no_candidates() -> None:
    gw = _ScriptedGateway(json.dumps([]))
    result = asyncio.run(extract_events(DOCUMENT, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.source == "llm"
    assert result.accepted == ()
    assert result.rejected == ()
