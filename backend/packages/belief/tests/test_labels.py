from stocksense_belief.evidence import EVIDENCE_TYPES
from stocksense_belief.labels import describe_challenge, describe_key


def test_every_evidence_type_has_words_for_a_person() -> None:
    for evidence_type in EVIDENCE_TYPES:
        words = describe_key(f"{evidence_type}:weak")
        assert "." not in words and "_" not in words, words


def test_a_key_reads_as_what_happened_and_how_strongly() -> None:
    assert describe_key("technical.breakout_20d:strong") == (
        "Closed above its 20-session high (strong)"
    )
    assert describe_key("event.order_win.positive:weak") == "Event order win positive (weak)"


def test_a_challenge_says_what_was_found_and_what_it_did() -> None:
    assert describe_challenge("thin_sample", "downweight") == (
        "Few past cases behind a signal: its weight was reduced"
    )
    assert describe_challenge("staleness", "block") == (
        "The data is out of date: the belief is not to be acted on"
    )
