"""StockSense document pipeline: content dedup, chunking, symbol tagging and embeddings for the
News and Filings Scouts (PHASE-05 §6.2)."""

from stocksense_documents.chunking import DEFAULT_CHUNK_WORDS, DEFAULT_OVERLAP_WORDS, chunk_text
from stocksense_documents.embedding import (
    EMBEDDING_DIM,
    EMBEDDING_MODEL,
    embed,
    to_pgvector_literal,
)
from stocksense_documents.hashing import content_hash, normalise
from stocksense_documents.tagging import tag_symbols

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_CHUNK_WORDS",
    "DEFAULT_OVERLAP_WORDS",
    "EMBEDDING_DIM",
    "EMBEDDING_MODEL",
    "chunk_text",
    "content_hash",
    "embed",
    "normalise",
    "tag_symbols",
    "to_pgvector_literal",
]
