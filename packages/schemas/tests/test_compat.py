from stocksense_schemas.compat import find_breaking_changes


def test_no_change_is_not_breaking() -> None:
    schema = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    assert find_breaking_changes(schema, schema) == []


def test_adding_optional_field_is_not_breaking() -> None:
    old = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    new = {
        "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
        "required": ["a"],
    }
    assert find_breaking_changes(old, new) == []


def test_removing_a_field_is_breaking() -> None:
    old = {"properties": {"a": {"type": "string"}, "b": {"type": "integer"}}, "required": ["a"]}
    new = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    breaks = find_breaking_changes(old, new)
    assert len(breaks) == 1
    assert breaks[0].field == "b"


def test_changing_a_field_type_is_breaking() -> None:
    old = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    new = {"properties": {"a": {"type": "integer"}}, "required": ["a"]}
    breaks = find_breaking_changes(old, new)
    assert len(breaks) == 1
    assert breaks[0].field == "a"


def test_new_required_field_with_no_prior_default_is_breaking() -> None:
    old = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    new = {
        "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
        "required": ["a", "b"],
    }
    breaks = find_breaking_changes(old, new)
    assert len(breaks) == 1
    assert breaks[0].field == "b"


def test_making_a_required_field_optional_is_not_breaking() -> None:
    old = {"properties": {"a": {"type": "string"}}, "required": ["a"]}
    new = {"properties": {"a": {"type": "string"}}, "required": []}
    assert find_breaking_changes(old, new) == []
