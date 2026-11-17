"""Text embedding for pgvector similarity search (PHASE-05 §6.2.3, V11).

`EMBEDDING_MODEL` is a deterministic hashing-trick embedding (a fixed-size bag-of-words vector,
unit-normalised) - no model download, no network call, no API key, so pgvector storage,
similarity search and story clustering can all be built and tested now. It is intentionally
labelled with its own model id (not something that looks like a real provider's) so a later swap
to a real embedding model (OpenAI/Groq/a local sentence-transformer) is a clean migration: filter
by `embedding_model` and backfill, rather than silently comparing incomparable vectors. Recorded
per chunk in `docs.document_chunks.embedding_model`, per PHASE-05 §6.2.3's "embedding model
recorded" requirement.
"""

from __future__ import annotations

import hashlib
import math
import re

EMBEDDING_DIM = 256
EMBEDDING_MODEL = "hashing-v1"

_TOKEN = re.compile(r"[a-z0-9]+")


def _tokenise(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _bucket(token: str) -> int:
    digest = hashlib.sha256(token.encode()).digest()
    return int.from_bytes(digest[:4], "big") % EMBEDDING_DIM


def embed(text: str, *, dim: int = EMBEDDING_DIM) -> list[float]:
    """A unit-normalised, dim-dimensional hashed bag-of-words vector. The zero vector (empty or
    all-punctuation text) is returned unnormalised, since there is no direction to normalise to."""
    vector = [0.0] * dim
    for token in _tokenise(text):
        vector[_bucket(token) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector
    return [v / norm for v in vector]


def to_pgvector_literal(vector: list[float]) -> str:
    """The text form pgvector's input function accepts, for an asyncpg query parameter cast with
    `$n::vector` (no `pgvector` Python codec package is installed)."""
    return "[" + ",".join(repr(v) for v in vector) + "]"
