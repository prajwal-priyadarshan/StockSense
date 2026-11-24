import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime

import pytest
from stocksense_agents.narrator import Fact, check_narrative, narrate, template_narrative
from stocksense_agents.numbers import extract_numbers, unsupported_numbers
from stocksense_agents.quotes import ExtractedEvidence, check_quote, validate_extractions
from stocksense_agents.skeptic import Challenge, run_skeptic
from stocksense_clock import ReplayClock
from stocksense_llm_client import BudgetExceeded, LLMGateway, LLMRequest, LLMResponse

SOURCE = (
    "Infosys reported a 12.5% rise in deal wins. The company said demand in Europe "
    "“remained resilient” through the quarter, while margins were steady."
)


# --- quotes: the adversarial set from the acceptance criteria -----------------------------------


def test_a_verbatim_quote_is_accepted() -> None:
    ok, _ = check_quote("a 12.5% rise in deal wins", SOURCE)
    assert ok


def test_case_whitespace_and_smart_quotes_do_not_matter() -> None:
    assert check_quote("REMAINED   RESILIENT", SOURCE)[0]
    assert check_quote('"remained resilient"', SOURCE)[0]


@pytest.mark.parametrize(
    "fabricated",
    [
        "Infosys guided for a 20% rise in deal wins",  # a number changed
        "demand in Europe was weak throughout the quarter",  # a paraphrase
        "Infosys announced a buyback of shares",  # invented fact
        "rise in deal wins. Margins were steady",  # two fragments stitched across a gap
    ],
)
def test_fabricated_or_altered_quotes_are_rejected(fabricated: str) -> None:
    ok, reason = check_quote(fabricated, SOURCE)
    assert not ok
    assert "verbatim" in reason or "shorter" in reason


def test_a_very_short_quote_is_rejected_even_if_it_appears() -> None:
    ok, reason = check_quote("margins", SOURCE)
    assert not ok and "shorter" in reason


def test_an_extraction_whose_source_is_unknown_is_rejected() -> None:
    item = ExtractedEvidence("news.deal_wins_up", "a 12.5% rise in deal wins", "missing")
    accepted, checks = validate_extractions([item], {"doc1": SOURCE})
    assert accepted == [] and checks[0].reason == "unknown source"


def test_validation_keeps_only_the_verbatim_items() -> None:
    good = ExtractedEvidence("news.deal_wins_up", "a 12.5% rise in deal wins", "doc1")
    bad = ExtractedEvidence("news.buyback", "Infosys announced a buyback of shares", "doc1")
    accepted, _ = validate_extractions([good, bad], {"doc1": SOURCE})
    assert accepted == [good]


# --- numbers: every answer number must trace to a fact --------------------------------------------


def test_numbers_are_parsed_with_their_precision_and_percent_flag() -> None:
    parsed = extract_numbers("up 62% or 0.6100, about 1,250 shares")
    assert (62.0, 0, True) in parsed
    assert (0.61, 4, False) in parsed
    assert (1250.0, 0, False) in parsed


def test_a_percentage_matches_a_fraction_fact_and_a_stray_number_is_flagged() -> None:
    facts = "belief rerate 0.6100; horizon 5; range 0.2500"
    assert unsupported_numbers("rerate 61%, horizon 5", facts) == []
    assert unsupported_numbers("rerate 73% over 5 sessions", facts) == ["73%"]


def test_a_number_that_only_rounds_to_a_fact_is_flagged_at_the_answer_precision() -> None:
    assert unsupported_numbers("0.6", "value 0.6100") == []
    assert unsupported_numbers("0.61234", "value 0.6100") == ["0.61234"]


FACTS_TEXT = "F1: rerate probability 14%. F2: range probability 72%. F3: derate probability 13%."


def test_numbered_list_markers_are_not_claims() -> None:
    # A model that lays an answer out as "1. ... 2. ... 3." is numbering its points, not stating
    # figures. Rejecting those answers threw away good ones for the template.
    answer = "1. Re-rating is 14%.\n2. Range-bound is 72%.\n3. De-rating is 13%."
    assert unsupported_numbers(answer, FACTS_TEXT) == []


def test_a_list_marker_does_not_hide_an_invented_number() -> None:
    assert unsupported_numbers("1. Re-rating is 99%.", FACTS_TEXT) == ["99%"]


def test_only_sequential_markers_are_ignored() -> None:
    # A line that opens with a number that is not the next list marker is still a claim.
    assert unsupported_numbers("1. Re-rating is 14%.\n7. is also high", FACTS_TEXT) == ["7"]
    assert unsupported_numbers("There were 2. things", FACTS_TEXT) == ["2"]


def test_a_second_list_may_restart_at_one() -> None:
    answer = "1. Re-rating is 14%.\n2. Range is 72%.\n\nThen:\n1. De-rating is 13%."
    assert unsupported_numbers(answer, FACTS_TEXT) == []


# --- narrator: model text is checked, and a failed check falls back to the template -------------


@dataclass
class _ScriptedGateway:
    reply: str | Exception

    async def complete(self, request: LLMRequest) -> LLMResponse:
        if isinstance(self.reply, Exception):
            raise self.reply
        return LLMResponse(self.reply, request.model, 1, 1, 0.0)


FACTS = [
    Fact("F1", "Re-rating is 61% likely over 5 sessions."),
    Fact("F2", "Range is 25% likely."),
]


def test_a_clean_answer_that_cites_known_facts_is_used() -> None:
    gw = _ScriptedGateway("Re-rating is 61% likely [F1]. Range is 25% likely [F2].")
    result = asyncio.run(narrate(FACTS, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.source == "llm" and result.reasons == ()


def test_an_answer_with_an_invented_number_falls_back_to_the_template() -> None:
    gw = _ScriptedGateway("Re-rating is 88% likely [F1].")
    result = asyncio.run(narrate(FACTS, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.source == "template"
    assert result.text == template_narrative(FACTS)
    assert any("88" in v for v in result.reasons)


def test_an_answer_citing_a_missing_fact_is_rejected() -> None:
    problems = check_narrative("Likely [F9].", FACTS)
    assert "citation to unknown fact F9" in problems


def test_a_budget_stop_or_outage_falls_back_with_the_reason_recorded() -> None:
    gw = _ScriptedGateway(BudgetExceeded("daily limit"))
    result = asyncio.run(narrate(FACTS, gateway=gw, model="m"))  # type: ignore[arg-type]
    assert result.source == "template"
    assert result.reasons == ("model unavailable: BudgetExceeded",)


def test_the_real_gateway_budget_stop_reaches_the_narrator_as_a_fallback() -> None:
    class _Provider:
        async def complete(self, request: LLMRequest) -> LLMResponse:  # pragma: no cover
            raise AssertionError("the budget should stop this before the provider is called")

    gateway = LLMGateway(
        _Provider(),
        clock=ReplayClock(datetime(2026, 10, 6, tzinfo=UTC)),
        daily_budget_usd=0.0,
        price_per_million_tokens=(1e6, 1e6),
    )
    result = asyncio.run(narrate(FACTS, gateway=gateway, model="m"))
    assert result.source == "template"


# --- skeptic: the checks and what they may do -----------------------------------------------


def _skeptic(**overrides: object):  # type: ignore[no-untyped-def]
    args: dict[str, object] = {
        "as_of": date(2026, 10, 6),
        "last_bar": date(2026, 10, 6),
        "evidence_dates": {},
        "key_weights": {"breakout_20d:strong": 0.5, "volume_spike:weak": 0.5},
        "cluster_weights": {"c1": 0.5, "c2": 0.5},
        "cluster_keys": {"c1": ("breakout_20d:strong",), "c2": ("volume_spike:weak",)},
        "observations": {"breakout_20d:strong": 500, "volume_spike:weak": 500},
        "total_weight": 1.0,
    }
    args.update(overrides)
    return run_skeptic(**args)  # type: ignore[arg-type]


def test_a_clean_belief_raises_no_challenge() -> None:
    assert _skeptic() == []


def test_stale_data_blocks_the_belief() -> None:
    challenges = _skeptic(last_bar=date(2026, 9, 20))
    assert [c.check for c in challenges] == ["staleness"]
    assert challenges[0].action == "block"


def test_evidence_dated_after_the_belief_blocks_it() -> None:
    challenges = _skeptic(evidence_dates={"breakout_20d:strong": date(2026, 10, 7)})
    assert any(c.check == "look_ahead" and c.action == "block" for c in challenges)


def test_one_dominant_cluster_is_downweighted_as_a_single_story() -> None:
    challenges = _skeptic(cluster_weights={"c1": 0.8, "c2": 0.2}, total_weight=1.0)
    assert any(c.check == "concentration" and c.factor == 0.7 for c in challenges)


def test_thin_samples_and_conflict_are_flagged() -> None:
    challenges = _skeptic(
        key_weights={"breakout_20d:strong": 0.5, "breakdown_20d:strong": 0.5},
        observations={"breakout_20d:strong": 20, "breakdown_20d:strong": 500},
        total_weight=1.0,
    )
    checks = {c.check for c in challenges}
    assert "thin_sample" in checks and "conflict" in checks


def test_challenge_factors_are_validated_against_their_direction() -> None:
    with pytest.raises(ValueError, match="downweight"):
        Challenge("x", "downweight", ("k",), 1.5)
    with pytest.raises(ValueError, match="widen"):
        Challenge("x", "widen", (), 0.8)


def test_with_no_model_configured_the_template_is_used_and_says_so() -> None:
    result = asyncio.run(narrate(FACTS, gateway=None, model="m"))
    assert result.source == "template"
    assert result.reasons == ("no model configured",)
    assert result.text == template_narrative(FACTS)


def test_recommendation_language_is_rejected_even_with_correct_numbers() -> None:
    problems = check_narrative("Re-rating is 61% likely, so buy [F1].", FACTS[:1])
    assert "recommendation language: buy" in problems


def test_an_empty_model_answer_falls_back_to_the_template() -> None:
    import asyncio

    from stocksense_agents.narrator import narrate

    class Gateway:
        async def complete(self, request: object) -> object:
            return type("R", (), {"text": "   "})()

    narrative = asyncio.run(narrate(FACTS[:1], gateway=Gateway(), model="m"))  # type: ignore[arg-type]
    assert narrative.source == "template" and narrative.reasons == (
        "model returned no usable text",
    )
    assert "[F1]" in narrative.text


def test_a_number_inside_an_identifier_supports_a_faithful_restatement_but_nothing_else() -> None:
    from stocksense_agents.numbers import unsupported_numbers

    facts = "Evidence technical.breakout_20d:strong carries weight 0.77."
    assert unsupported_numbers("A 20-day breakout carries 0.77 of the weight.", facts) == []
    assert unsupported_numbers("A 30-day breakout carries 0.77 of the weight.", facts) == ["30"]


def test_an_event_claim_only_one_outlet_made_is_downweighted_and_a_corroborated_one_is_not() -> (
    None
):
    from datetime import date

    from stocksense_agents.skeptic import SINGLE_SOURCE_FACTOR, run_skeptic

    common = {
        "as_of": date(2026, 11, 17),
        "last_bar": date(2026, 11, 17),
        "evidence_dates": {"event.order_win:strong": date(2026, 11, 17)},
        "key_weights": {"event.order_win:strong": 1.0},
        "cluster_weights": {"story-1": 1.0},
        "cluster_keys": {"story-1": ("event.order_win:strong",)},
        "observations": {"event.order_win:strong": 500},
        "total_weight": 1.0,
    }
    one = run_skeptic(**common, cluster_sources={"story-1": 1})  # type: ignore[arg-type]
    hit = [c for c in one if c.check == "single_source"]
    assert hit and hit[0].factor == SINGLE_SOURCE_FACTOR and hit[0].action == "downweight"
    several = run_skeptic(**common, cluster_sources={"story-1": 3})  # type: ignore[arg-type]
    assert not [c for c in several if c.check == "single_source"]
    assert not [c for c in run_skeptic(**common) if c.check == "single_source"]  # no data: no claim


def test_a_rejected_model_answer_is_logged_with_its_text(caplog: pytest.LogCaptureFixture) -> None:
    # The stored message only keeps the fallback, so without this the rejected text is lost and a
    # recurring rejection cannot be diagnosed.
    facts = [Fact("F1", "rerate probability 14%.")]

    @dataclass
    class _Gateway:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            return LLMResponse(
                text="Re-rating is 99% likely, as the facts show [F1].",
                model="m",
                input_tokens=1,
                output_tokens=1,
                cost_usd=0.0,
            )

    with caplog.at_level("WARNING", logger="stocksense_agents.narrator"):
        result = asyncio.run(narrate(facts, gateway=_Gateway(), model="m"))  # type: ignore[arg-type]
    assert result.source == "template"
    record = next(r for r in caplog.records if r.getMessage() == "narrative_rejected")
    assert "unsupported number 99%" in str(record.__dict__["problems"])
    assert "Re-rating is 99%" in str(record.__dict__["text"])


def test_a_claim_the_facts_never_make_is_rejected() -> None:
    # The numbers can all be right while the story is invented: the facts are the model's own
    # scenario probabilities, not analyst opinions.
    facts = [Fact("F1", "INFY over 5 sessions: re-rating probability 14%.")]
    problems = check_narrative("14% of analysts upgrade INFY [F1].", facts)
    assert "unsupported term: analysts" in problems
    assert "unsupported term: upgrade" in problems


def test_such_a_term_is_allowed_when_a_fact_uses_it() -> None:
    facts = [Fact("F1", "The news item says analysts upgraded INFY, a 14% move.")]
    assert check_narrative("Analysts upgraded INFY [F1], a 14% move.", facts) == []


def test_the_prompt_says_what_the_scenario_probabilities_are() -> None:
    from stocksense_agents.narrator import SYSTEM_PROMPT

    assert "not analyst" in SYSTEM_PROMPT.lower()
