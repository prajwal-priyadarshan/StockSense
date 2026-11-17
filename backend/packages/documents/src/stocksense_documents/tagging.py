"""Rule-based symbol tagging (PHASE-05 §6.2.2): "ticker/name dictionary first". An LLM fallback
for ambiguous items is not built - ambiguous items are simply left untagged (an empty `symbols`
list), which is the safe default (no evidence is ever attributed to the wrong symbol)."""

from __future__ import annotations

import re
from collections.abc import Iterable


def _ticker_pattern(symbol: str) -> re.Pattern[str]:
    # Word boundaries so "TATA" doesn't match inside "TATASTEEL" and vice versa.
    return re.compile(rf"\b{re.escape(symbol)}\b")


def tag_symbols(text: str, known_symbols: Iterable[str]) -> list[str]:
    """Every known ticker that appears as a whole word in `text` (case-sensitive - tickers are
    uppercase by convention, and matching a lowercase common word to a ticker by accident, e.g.
    "it" to a ticker "IT", would be a false positive)."""
    matched = {symbol for symbol in known_symbols if _ticker_pattern(symbol).search(text)}
    return sorted(matched)
