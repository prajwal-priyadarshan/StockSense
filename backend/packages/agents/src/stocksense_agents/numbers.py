"""Numeric post-validation for LLM text (PHASE-05 §6.7, acceptance: 100% of numbers trace to the
computed facts). The model may phrase a result but may not introduce a number the code did not
compute. Every numeric token in the answer must match a number in the facts, at the precision the
answer uses."""

from __future__ import annotations

import re
from collections.abc import Iterable

_NUMBER = re.compile(
    r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![\w.])[-+]?\d+(?:\.\d+)?%?"
)


_EMBEDDED_DIGITS = re.compile(r"(?<=[A-Za-z_])(\d+)(?=[A-Za-z_])")
_LIST_MARKER = re.compile(r"^([ \t]*)(\d{1,2})[.)][ \t]+", re.MULTILINE)


def _without_list_markers(text: str) -> str:
    """Blank out the ordinals of a numbered list ("1. ... 2. ..."): they number the points, they
    are not figures. Only a marker that continues the list (or starts one at 1) counts, so a line
    that merely opens with some other number is still checked and cannot hide an invented figure."""
    expected = 1
    pieces: list[str] = []
    last = 0
    for match in _LIST_MARKER.finditer(text):
        ordinal = int(match.group(2))
        if ordinal != 1 and ordinal != expected:
            continue
        expected = ordinal + 1
        pieces.append(text[last : match.start(2)])
        last = match.end()
    pieces.append(text[last:])
    return "".join(pieces)


def extract_numbers(text: str) -> list[tuple[float, int, bool]]:
    """(value, decimals, is_percent) for every number in `text`. Commas are thousands separators."""
    out: list[tuple[float, int, bool]] = []
    for match in _NUMBER.finditer(text):
        token = match.group(0)
        is_percent = token.endswith("%")
        digits = token.rstrip("%").replace(",", "")
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        out.append((float(digits), decimals, is_percent))
    return out


def unsupported_numbers(answer: str, facts: str) -> list[str]:
    """Numbers in `answer` that no number in `facts` supports. A percentage matches either the
    percentage of a fact or the fact itself, and matching is done at the answer's precision."""
    fact_values = [value for value, _, _ in extract_numbers(facts)]
    # Digits inside an identifier ("breakout_20d") are numbers the facts contain too: the model
    # restating that as "a 20-day breakout" is faithful, not invented. They count as supported.
    fact_values += [float(d) for d in _EMBEDDED_DIGITS.findall(facts)]
    violations: list[str] = []
    for value, decimals, is_percent in extract_numbers(_without_list_markers(answer)):
        candidates: Iterable[float] = fact_values
        if is_percent:
            candidates = [*fact_values, *(v * 100 for v in fact_values)]
        if not any(round(c, decimals) == round(value, decimals) for c in candidates):
            violations.append(f"{value:g}{'%' if is_percent else ''}")
    return violations
