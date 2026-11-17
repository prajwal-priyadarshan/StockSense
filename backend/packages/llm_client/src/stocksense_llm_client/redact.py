"""Redaction of personal and secret-looking data before a prompt leaves the process (PHASE-05
§6.1). It is a best-effort filter for the obvious patterns, not a guarantee, so prompts must not
carry personal data in the first place."""

from __future__ import annotations

import re

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"(?<!\d)(?:\+91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}(?!\d)"), "[phone]"),
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), "[pan]"),
    (re.compile(r"\b(?:sk|pk|key|tok)[-_][A-Za-z0-9]{16,}\b"), "[secret]"),
)


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
