from stocksense_documents import tag_symbols


def test_tag_symbols_matches_whole_word_tickers() -> None:
    text = "INFY reported strong Q2 results; TCS was unaffected."
    assert tag_symbols(text, ["INFY", "TCS", "WIPRO"]) == ["INFY", "TCS"]


def test_tag_symbols_does_not_match_a_ticker_as_a_substring() -> None:
    text = "TATASTEEL announced a new plant."
    assert tag_symbols(text, ["TATA"]) == []


def test_tag_symbols_is_case_sensitive_to_avoid_common_word_false_positives() -> None:
    text = "it was a good day for the market"
    assert tag_symbols(text, ["IT"]) == []


def test_tag_symbols_returns_empty_list_for_no_match() -> None:
    assert tag_symbols("nothing relevant here", ["INFY", "TCS"]) == []


def test_ambiguous_tickers_need_the_models_confirmation_and_failure_drops_them() -> None:
    import asyncio

    from stocksense_documents.tagging import tag_symbols_confirmed

    known = {"INFY", "ITC", "LT", "TCS"}
    text = "INFY and ITC rose, while the LT tag in the legal notice was unrelated."

    async def says(reply: str):  # type: ignore[no-untyped-def]
        async def ask(system: str, user: str) -> str:
            return reply

        return await tag_symbols_confirmed(text, known, ask)

    # The model confirms ITC only: INFY (not ambiguous) stays, LT is dropped.
    assert asyncio.run(says('["ITC"]')) == ["INFY", "ITC"]
    # It cannot confirm a ticker it was not asked about, however it is phrased.
    assert asyncio.run(says('["ITC", "TCS", "HDFCBANK"]')) == ["INFY", "ITC"]
    # Garbage, a non-list, or a failing model all fall back to dropping the ambiguous tickers.
    assert asyncio.run(says("not json")) == ["INFY"]
    assert asyncio.run(says('{"ITC": true}')) == ["INFY"]

    async def broken(system: str, user: str) -> str:
        raise TimeoutError("model unavailable")

    assert asyncio.run(tag_symbols_confirmed(text, known, broken)) == ["INFY"]

    async def never(system: str, user: str) -> str:
        raise AssertionError("no ambiguous ticker, so the model must not be called")

    assert asyncio.run(tag_symbols_confirmed("TCS beat estimates", known, never)) == ["TCS"]
