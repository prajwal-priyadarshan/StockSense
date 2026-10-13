import pytest
from stocksense_documents import chunk_text


def test_chunk_text_returns_one_chunk_for_short_text() -> None:
    chunks = chunk_text("one two three", chunk_words=150, overlap_words=30)
    assert chunks == ["one two three"]


def test_chunk_text_returns_empty_list_for_empty_text() -> None:
    assert chunk_text("") == []


def test_chunk_text_overlaps_consecutive_chunks() -> None:
    words = [f"w{i}" for i in range(25)]
    text = " ".join(words)
    chunks = chunk_text(text, chunk_words=10, overlap_words=4)
    assert chunks[0] == " ".join(words[0:10])
    assert chunks[1] == " ".join(words[6:16])  # step = 10 - 4 = 6
    # Every word appears in at least one chunk - nothing is silently dropped.
    seen = set(" ".join(chunks).split())
    assert seen == set(words)


def test_chunk_text_rejects_overlap_at_least_as_large_as_chunk_size() -> None:
    with pytest.raises(ValueError, match="chunk_words must exceed overlap_words"):
        chunk_text("a b c", chunk_words=10, overlap_words=10)
