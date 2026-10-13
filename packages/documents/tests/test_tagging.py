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
