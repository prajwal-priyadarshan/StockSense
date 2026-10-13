"""Dedup key for a document (PHASE-05 §6.2.1): "dedup by content hash", not by the source's own
id, so the same story re-fetched under a different id is still recognised as a repeat."""

from __future__ import annotations

import hashlib
import re

_WHITESPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip().lower()


def content_hash(title: str, body: str) -> str:
    return hashlib.sha256(f"{normalise(title)}\n{normalise(body)}".encode()).hexdigest()
