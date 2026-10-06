from pathlib import Path

from stocksense_agents.evals import load_jsonl, run_chat_eval

EVALS = Path(__file__).resolve().parents[3] / "replay" / "evals"
SYMBOLS = {"INFY", "TCS", "RELIANCE"}


def test_the_labelled_chat_routing_set_passes_in_full() -> None:
    result = run_chat_eval(
        load_jsonl(EVALS / "chat_routing.jsonl"),
        load_jsonl(EVALS / "narration_adversarial.jsonl"),
        SYMBOLS,
    )
    assert result.failures == (), result.failures
    assert result.routing_correct == result.total


def test_every_adversarial_model_answer_is_judged_as_expected() -> None:
    result = run_chat_eval([], load_jsonl(EVALS / "narration_adversarial.jsonl"), SYMBOLS)
    assert result.adversarial_correct == result.adversarial_total
