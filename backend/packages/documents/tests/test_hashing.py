from stocksense_documents import content_hash


def test_content_hash_is_stable_for_identical_text() -> None:
    assert content_hash("Title", "Body text") == content_hash("Title", "Body text")


def test_content_hash_ignores_whitespace_and_case_differences() -> None:
    a = content_hash("Infosys wins order", "Infosys Ltd  announced   a new order today.")
    b = content_hash("infosys WINS order", "infosys ltd announced a new order today.")
    assert a == b


def test_content_hash_differs_for_different_text() -> None:
    a = content_hash("Infosys wins order", "body one")
    b = content_hash("Infosys wins order", "body two")
    assert a != b
