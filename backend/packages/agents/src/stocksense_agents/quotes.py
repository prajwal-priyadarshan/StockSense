"""Quote validation for LLM-extracted evidence (PHASE-05 §6.3, acceptance: fabricated quotes are
rejected).

An extracted item is kept only when its quote appears verbatim in the source text, after
Unicode normalisation, whitespace collapsing, quote and dash folding, and case folding. Anything
else, including a paraphrase, a quote with one number changed, or two sentences joined as one, is
rejected with the reason.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

MIN_QUOTE_CHARS = 12  # shorter quotes match too many sources to prove anything

_FOLD = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        " ": " ",
    }
)


def normalise(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).translate(_FOLD)
    return re.sub(r"\s+", " ", folded).strip().casefold()


@dataclass(frozen=True)
class ExtractedEvidence:
    evidence_type: str
    quote: str
    source_id: str


@dataclass(frozen=True)
class QuoteCheck:
    item: ExtractedEvidence
    accepted: bool
    reason: str


def check_quote(quote: str, source_text: str) -> tuple[bool, str]:
    needle = normalise(quote)
    if len(needle) < MIN_QUOTE_CHARS:
        return False, f"quote shorter than {MIN_QUOTE_CHARS} characters"
    if needle not in normalise(source_text):
        return False, "quote is not a verbatim substring of its source"
    return True, "verbatim"


def validate_extractions(
    items: Sequence[ExtractedEvidence], sources: dict[str, str]
) -> tuple[list[ExtractedEvidence], list[QuoteCheck]]:
    """Split extracted items into accepted and rejected. An item whose source is unknown is
    rejected too: a quote with no source to check it against cannot be verified."""
    checks: list[QuoteCheck] = []
    accepted: list[ExtractedEvidence] = []
    for item in items:
        source = sources.get(item.source_id)
        if source is None:
            checks.append(QuoteCheck(item, False, "unknown source"))
            continue
        ok, reason = check_quote(item.quote, source)
        checks.append(QuoteCheck(item, ok, reason))
        if ok:
            accepted.append(item)
    return accepted, checks
