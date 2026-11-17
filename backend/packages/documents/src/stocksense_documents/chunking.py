"""Chunk a document's raw text for embedding (PHASE-05 §6.2.3). Word-based with overlap, so a
claim split across a chunk boundary still appears whole in at least one chunk."""

from __future__ import annotations

DEFAULT_CHUNK_WORDS = 150
DEFAULT_OVERLAP_WORDS = 30


def chunk_text(
    text: str,
    *,
    chunk_words: int = DEFAULT_CHUNK_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[str]:
    if chunk_words <= overlap_words:
        raise ValueError("chunk_words must exceed overlap_words, or chunking never advances")
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    step = chunk_words - overlap_words
    for start in range(0, len(words), step):
        chunk = " ".join(words[start : start + chunk_words])
        chunks.append(chunk)
        if start + chunk_words >= len(words):
            break
    return chunks
