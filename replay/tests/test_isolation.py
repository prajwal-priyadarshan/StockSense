import pytest
from stocksense_replay import isolated_schema, isolated_topic, validate_run_id


def test_validate_run_id_accepts_lowercase_alnum_underscore() -> None:
    validate_run_id("sample_run_1")


@pytest.mark.parametrize("bad", ["", "Has-Upper", "has space", "semi;colon", "x" * 41])
def test_validate_run_id_rejects_bad_ids(bad: str) -> None:
    with pytest.raises(ValueError, match="invalid replay run_id"):
        validate_run_id(bad)


def test_isolated_topic_prefixes_with_replay_and_run_id() -> None:
    assert isolated_topic("sample", "sample.created") == "replay.sample.sample.created"


def test_isolated_schema_prefixes_with_replay_underscore() -> None:
    assert isolated_schema("sample") == "replay_sample"


def test_isolated_topic_rejects_invalid_run_id() -> None:
    with pytest.raises(ValueError, match="invalid replay run_id"):
        isolated_topic("Bad Run", "sample.created")
