from stocksense_agents.conductor import route
from stocksense_agents.facts import belief_facts, calibration_facts, screener_facts
from stocksense_agents.narrator import check_narrative, plain_text, template_narrative

SYMBOLS = {"INFY", "TCS", "RELIANCE", "HDFCBANK"}


def test_a_clear_question_about_one_stock_is_routed() -> None:
    r = route("What is the belief for INFY over 5 sessions?", SYMBOLS)
    assert r.answerable and r.intent == "belief" and r.symbol == "INFY" and r.horizon == 5


def test_a_stock_name_is_matched_case_insensitively_and_whole_word_only() -> None:
    assert route("show the forecast for infy", SYMBOLS).symbol == "INFY"
    assert route("is TCSX interesting?", SYMBOLS).intent is None  # no intent, so no symbol match
    assert route("forecast for TCSX", SYMBOLS).clarify == "Which stock do you mean?"


def test_an_ambiguous_intent_gets_a_question_not_a_guess() -> None:
    r = route("INFY belief and forecast", SYMBOLS)
    assert not r.answerable
    assert r.clarify is not None and "belief or forecast" in r.clarify


def test_a_missing_stock_gets_a_question() -> None:
    r = route("what is the belief?", SYMBOLS)
    assert r.clarify == "Which stock do you mean?"


def test_two_stocks_for_one_question_get_a_question() -> None:
    r = route("what is the belief for INFY and TCS", SYMBOLS)
    assert r.clarify == "Which one: INFY or TCS?"
    assert route("compare the belief for INFY and TCS", SYMBOLS).intent == "compare"


def test_an_unsupported_horizon_is_asked_about_not_silently_changed() -> None:
    r = route("INFY belief over 10 days", SYMBOLS)
    assert r.clarify is not None and "1, 5 and 20" in r.clarify


def test_a_request_for_a_trade_call_is_answered_with_the_belief_never_a_call() -> None:
    r = route("should I buy INFY now?", SYMBOLS)
    assert r.answerable and r.intent == "belief" and r.symbol == "INFY" and r.advice is True
    assert route("is TCS a good buy over 20 days", SYMBOLS).horizon == 20


def test_advice_questions_without_one_clear_stock_ask_which() -> None:
    assert route("should I buy something", SYMBOLS).clarify == "Which stock do you mean?"
    both = route("should I buy INFY or TCS", SYMBOLS)
    assert both.clarify is not None and both.advice


def test_comparison_needs_two_to_five_named_stocks() -> None:
    ok = route("compare TCS and INFY over 5 days", SYMBOLS)
    assert ok.answerable and ok.intent == "compare" and ok.symbols == ("INFY", "TCS")
    one = route("compare INFY", SYMBOLS)
    assert one.clarify is not None and "two to five" in one.clarify


def test_empty_or_greeting_messages_get_a_question() -> None:
    assert not route("   ", SYMBOLS).answerable
    assert not route("hello there", SYMBOLS).answerable


def test_screener_and_calibration_need_no_stock() -> None:
    assert route("show the top re-rating names", SYMBOLS).intent == "screener"
    assert route("how well calibrated is the model", SYMBOLS).intent == "calibration"


def test_belief_facts_cover_every_scenario_and_reasons() -> None:
    belief = {
        "probabilities": {"rerate": 0.61, "range": 0.27, "derate": 0.12},
        "top_keys": [["technical.breakout_20d:strong", 0.9]],
        "no_edge": True,
        "no_edge_reasons": ["no scenario above 45% (leader 61%)"],
    }
    facts = belief_facts(belief, horizon=5, symbol="INFY")
    text = " ".join(f.text for f in facts)
    assert "re-rating probability 61%" in text
    assert "No edge: no scenario above 45%" in text


def test_a_narrative_built_from_facts_passes_its_own_checks() -> None:
    belief = {
        "probabilities": {"rerate": 0.61, "range": 0.27, "derate": 0.12},
        "top_keys": [],
        "no_edge": False,
        "no_edge_reasons": [],
    }
    facts = belief_facts(belief, horizon=5, symbol="INFY")
    assert check_narrative(template_narrative(facts), facts) == []


def test_screener_and_calibration_facts_are_formatted_from_stored_values() -> None:
    rows = [{"symbol": "INFY", "score": 0.4, "probabilities": {"rerate": 0.6, "derate": 0.2}}]
    assert "INFY over 5 sessions" in screener_facts(rows, horizon=5, side="re-rating")[0].text
    windows = [
        {
            "model": "belief_v1",
            "horizon": 5,
            "window": 10**9,
            "n": 100,
            "coverage_80": 0.84,
            "mean_brier": 0.42,
        }
    ]
    text = calibration_facts(windows, model="belief_v1")[0].text
    assert "80% coverage 84.0%" in text and "Brier 0.420" in text


def test_a_one_session_horizon_reads_as_singular() -> None:
    from stocksense_agents.facts import sessions

    assert sessions(1) == "1 session"
    assert sessions(5) == "5 sessions"
    assert sessions(20) == "20 sessions"
    belief = {
        "probabilities": {"rerate": 0.61, "range": 0.27, "derate": 0.12},
        "top_keys": [],
        "no_edge": False,
        "no_edge_reasons": [],
    }
    assert belief_facts(belief, horizon=1, symbol="INFY")[0].text.startswith("INFY over 1 session:")
    rows = [{"symbol": "INFY", "score": 0.4, "probabilities": {"rerate": 0.6, "derate": 0.2}}]
    assert "INFY over 1 session:" in screener_facts(rows, horizon=1, side="re-rating")[0].text


def test_screener_facts_include_the_range_bound_share_when_it_is_stored() -> None:
    # Without it the model works the "remainder" out itself, states a number the facts never gave,
    # and the whole answer is rejected for it.
    rows = [
        {
            "symbol": "INFY",
            "score": 0.04,
            "probabilities": {"rerate": 0.14, "range": 0.72, "derate": 0.13},
        }
    ]
    text = screener_facts(rows, horizon=5, side="re-rating")[0].text
    assert "range-bound 72%" in text
    # A row without it (older stored data) still renders as before.
    bare = [{"symbol": "INFY", "score": 0.4, "probabilities": {"rerate": 0.6, "derate": 0.2}}]
    assert "range-bound" not in screener_facts(bare, horizon=5, side="re-rating")[0].text


def test_analyse_and_agent_questions_are_routed() -> None:
    run = route("analyse TCS", SYMBOLS)
    assert run.answerable and run.intent == "analyse" and run.symbol == "TCS"
    asked = route("what does the news agent say about TCS", SYMBOLS)
    assert asked.intent == "agent" and asked.agent == "news" and asked.symbol == "TCS"
    assert route("what does the fundamentals analyst think of INFY", SYMBOLS).agent == "fundamental"


def test_this_stock_means_the_one_last_talked_about() -> None:
    r = route("why is the news agent negative on this?", SYMBOLS, context_symbol="INFY")
    assert r.answerable and r.symbol == "INFY"
    assert route("what is the belief?", SYMBOLS, context_symbol="INFY").symbol is None


def test_a_models_hint_is_used_only_when_no_word_gives_the_intent() -> None:
    vague = route("how is TCS looking", SYMBOLS)
    assert vague.unmatched
    assert route("how is TCS looking", SYMBOLS, intent_hint="belief").intent == "belief"
    assert route("how is TCS looking", SYMBOLS, intent_hint="trade").unmatched
    assert route("TCS forecast", SYMBOLS, intent_hint="belief").intent == "forecast"


def test_markdown_marks_are_removed_from_a_model_answer() -> None:
    raw = "Outcomes:\n\n* A **re-rating** scenario [F1].\n- Range [F2], down -2% [F3]."
    assert plain_text(raw) == "Outcomes:\n\nA re-rating scenario [F1].\nRange [F2], down -2% [F3]."
