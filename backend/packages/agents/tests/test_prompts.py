import pytest
from stocksense_agents.event_analyst import EVENT_TYPES, SYSTEM_PROMPT
from stocksense_agents.prompts import load_prompt


def test_the_newest_version_of_a_prompt_is_loaded_by_name() -> None:
    prompt = load_prompt("extract_event")
    assert (prompt.prompt_id, prompt.version) == ("extract_event", 1)
    assert prompt.text == SYSTEM_PROMPT


def test_the_extraction_prompt_names_every_event_type_the_code_accepts() -> None:
    assert all(f"'{kind}'" in SYSTEM_PROMPT for kind in EVENT_TYPES)


def test_asking_for_a_prompt_that_does_not_exist_fails() -> None:
    with pytest.raises(LookupError):
        load_prompt("nothing")
