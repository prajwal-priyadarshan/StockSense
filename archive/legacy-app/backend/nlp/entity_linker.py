from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from groq import Groq
from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from config import settings
from models import Stock, TickerAlias

logger = logging.getLogger(__name__)

# ENHANCEMENT_PLAN.md §5.2: three-tier cascade, cheapest first.
_FUZZY_THRESHOLD = 88
_EXACT_BODY_CHARS = 1000  # tier 1 scans title + first 1000 chars of body
_LLM_BODY_CHARS = 1500  # keep the tier-3 prompt small/cheap
_JOIN_WORDS = {"and", "of", "the", "&"}

# Regulator/institution names that are a superstring of a real ticker's alias
# ("Reserve Bank of India" contains listed Bank of India's alias "Bank of
# India") - discovered via validate_entity_linking.py's negative-3 case.
# A match fully inside one of these is discarded outright rather than
# attributed to the unrelated company it happens to be a substring of.
_INSTITUTIONAL_PHRASES = [
    "Reserve Bank of India",
    "Securities and Exchange Board of India",
    "Small Industries Development Bank of India",
    "Export-Import Bank of India",
    "National Bank for Agriculture and Rural Development",
    "Insurance Regulatory and Development Authority of India",
]
_INSTITUTIONAL_PATTERNS = [re.compile(r"\b" + re.escape(p) + r"\b", re.IGNORECASE) for p in _INSTITUTIONAL_PHRASES]


def _institutional_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    for pattern in _INSTITUTIONAL_PATTERNS:
        spans.extend(m.span() for m in pattern.finditer(text))
    return spans


@dataclass(frozen=True)
class AliasEntry:
    stock_id: int
    ticker: str
    alias: str
    is_ambiguous: bool


@dataclass(frozen=True)
class LinkResult:
    stock_id: int
    ticker: str
    confidence: float
    is_primary: bool
    matched_via: str  # "exact" | "fuzzy" | "llm"
    matched_text: str | None


class AliasIndex:
    """Pre-built lookup structures for the linker - build once per ingest
    batch, not once per article.
    """

    def __init__(self, entries: list[AliasEntry]):
        # Longest alias first, so "HDFC Bank" claims its span before the
        # shorter, ambiguous "HDFC" gets a chance at the same text.
        self.entries = sorted(entries, key=lambda e: len(e.alias), reverse=True)
        self._patterns: list[tuple[re.Pattern, AliasEntry]] = [
            (re.compile(r"\b" + re.escape(e.alias) + r"\b", re.IGNORECASE), e) for e in self.entries
        ]
        self.by_alias_lower: dict[str, AliasEntry] = {e.alias.lower(): e for e in reversed(self.entries)}
        self.stock_id_by_ticker: dict[str, int] = {e.ticker: e.stock_id for e in self.entries}

    def exact_matches(self, text: str) -> list[tuple[AliasEntry, str, int]]:
        """(entry, matched literal text, start offset), skipping any span a
        longer alias already claimed."""
        claimed: list[tuple[int, int]] = []
        results = []
        for pattern, entry in self._patterns:
            for m in pattern.finditer(text):
                span = m.span()
                if any(span[0] >= c[0] and span[1] <= c[1] for c in claimed):
                    continue
                claimed.append(span)
                results.append((entry, m.group(0), span[0]))
        return results

    def fuzzy_choices(self) -> list[str]:
        return list(self.by_alias_lower.keys())


def build_alias_index(db: Session) -> AliasIndex:
    rows = (
        db.query(TickerAlias.stock_id, Stock.ticker, TickerAlias.alias, TickerAlias.is_ambiguous)
        .join(Stock, Stock.id == TickerAlias.stock_id)
        .all()
    )
    entries = [AliasEntry(stock_id=r[0], ticker=r[1], alias=r[2], is_ambiguous=r[3]) for r in rows]
    return AliasIndex(entries)


def _candidate_phrases(text: str, max_words: int = 4) -> set[str]:
    """Lightweight capitalized-phrase extraction for the fuzzy tier - no NER
    model needed since real company names in prose are capitalized, and this
    only has to catch spellings tier 1's exact match missed (e.g. "Larsen and
    Toubro" vs "Larsen & Toubro").
    """
    words = re.findall(r"[A-Za-z&]+", text)
    candidates: set[str] = set()
    n = len(words)
    for i in range(n):
        if not words[i][0].isupper():
            continue
        for length in range(1, max_words + 1):
            j = i + length
            if j > n:
                break
            span = words[i:j]
            if not span[-1][0].isupper():
                continue
            if any(not (w[0].isupper() or w.lower() in _JOIN_WORDS) for w in span[1:-1]):
                continue
            candidates.add(" ".join(span))
    return candidates


def _extract_json(text: str) -> dict | None:
    """Tolerant JSON extraction: strips ```json fences an LLM adds despite
    being told not to, and takes the first {...} block if there's stray prose
    around it.
    """
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned.strip())
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _llm_disambiguate(title: str, body_excerpt: str, index: AliasIndex) -> list[dict]:
    """Tier 3 (§5.2): one Groq call, strict JSON, only for articles tiers 1-2
    left unresolved or flagged ambiguous.
    """
    if not settings.GROQ_API_KEY:
        return []

    candidate_tickers = sorted(index.stock_id_by_ticker.keys())
    prompt = (
        "Which of these tickers, if any, is this news article primarily about, "
        "and which are only mentioned in passing (e.g. quoted as a competitor "
        "or analyst)?\n\n"
        f"Candidate tickers: {', '.join(candidate_tickers)}\n\n"
        f"Title: {title}\n\nBody: {body_excerpt}\n\n"
        'Return ONLY this JSON shape, no prose, no markdown fences:\n'
        '{"tickers": [{"symbol": "TCS.NS", "confidence": 0.0-1.0, "is_primary": true}]}\n'
        "If none of the candidate tickers are actually discussed, return "
        '{"tickers": []}.'
    )

    try:
        client = Groq(api_key=settings.GROQ_API_KEY)
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            max_tokens=400,
            temperature=0.0,
            messages=[
                {"role": "system", "content": "Return only the requested JSON. No prose, no markdown fences."},
                {"role": "user", "content": prompt},
            ],
        )
        text = response.choices[0].message.content or ""
        payload = _extract_json(text)
        if not payload or not isinstance(payload.get("tickers"), list):
            return []
        return payload["tickers"]
    except Exception as exc:
        # A bad key, a decommissioned model, or a rate limit should degrade
        # to "no tier-3 result", not blow up the whole ingest batch.
        logger.warning("entity_linker: LLM disambiguation failed (%s); skipping tier 3", exc)
        return []


def link_article(title: str, content: str | None, index: AliasIndex) -> list[LinkResult]:
    """Pure function, no DB access - takes a pre-built AliasIndex so a batch
    ingest can build it once and reuse it across every article.
    """
    body = content or ""
    exact_scan_text = f"{title}\n{body[:_EXACT_BODY_CHARS]}"

    # --- tier 1: exact alias match ---
    found: dict[int, LinkResult] = {}
    ambiguous_hit = False
    earliest_offset: dict[int, int] = {}
    # An ambiguous alias ("SBI") in the title that a non-ambiguous alias
    # ("State Bank of India") elsewhere in the same article confirms should
    # still count as that stock being named in the headline - tracked
    # separately from `found` since an ambiguous hit alone is never trusted.
    ambiguous_title_hit: set[int] = set()
    title_len = len(title)
    institutional_spans = _institutional_spans(exact_scan_text)

    for entry, matched_text, offset in index.exact_matches(exact_scan_text):
        match_end = offset + len(matched_text)
        if any(offset >= s[0] and match_end <= s[1] for s in institutional_spans):
            continue  # "Bank of India" inside "Reserve Bank of India" etc - not a real mention
        if entry.is_ambiguous:
            ambiguous_hit = True
            if offset < title_len:
                ambiguous_title_hit.add(entry.stock_id)
            continue  # never trust an ambiguous alias on tier 1/2 alone
        existing = found.get(entry.stock_id)
        if existing is None or 0.95 > existing.confidence:
            found[entry.stock_id] = LinkResult(
                stock_id=entry.stock_id,
                ticker=entry.ticker,
                confidence=0.95,
                is_primary=False,  # decided once, below, after all tiers run
                matched_via="exact",
                matched_text=matched_text,
            )
        earliest_offset[entry.stock_id] = min(earliest_offset.get(entry.stock_id, offset), offset)

    # --- tier 2: fuzzy match (only for spans tier 1 didn't already claim) ---
    fuzzy_choices = index.fuzzy_choices()
    if fuzzy_choices:
        for phrase in _candidate_phrases(exact_scan_text):
            match = process.extractOne(phrase, fuzzy_choices, scorer=fuzz.token_sort_ratio)
            if match is None:
                continue
            alias_text, score, _ = match
            if score < _FUZZY_THRESHOLD:
                continue
            entry = index.by_alias_lower[alias_text]
            if entry.is_ambiguous:
                ambiguous_hit = True
                continue
            if entry.stock_id in found:
                continue  # tier 1 already has this one, and at higher confidence
            confidence = 0.6 + (score - _FUZZY_THRESHOLD) / (100 - _FUZZY_THRESHOLD) * 0.25
            found[entry.stock_id] = LinkResult(
                stock_id=entry.stock_id,
                ticker=entry.ticker,
                confidence=round(confidence, 2),
                is_primary=False,
                matched_via="fuzzy",
                matched_text=phrase,
            )
            offset = exact_scan_text.lower().find(phrase.lower())
            if offset >= 0:
                earliest_offset[entry.stock_id] = min(earliest_offset.get(entry.stock_id, offset), offset)

    # --- tier 3: LLM disambiguation, only when 1-2 came up empty or ambiguous ---
    if not found or ambiguous_hit:
        llm_results = _llm_disambiguate(title, body[:_LLM_BODY_CHARS], index)
        for row in llm_results:
            symbol = row.get("symbol")
            stock_id = index.stock_id_by_ticker.get(symbol)
            if stock_id is None:
                continue
            # An ambiguous alias elsewhere in the article (for this stock or
            # another one) triggers tier 3 for the whole article, but that
            # must not clobber a stock this article already exact-matched
            # confidently on an unrelated, unambiguous alias - only fill in
            # what tier 1 actually left unresolved.
            if stock_id in found and found[stock_id].matched_via == "exact":
                continue
            try:
                confidence = float(row.get("confidence", 0.5))
            except (TypeError, ValueError):
                confidence = 0.5
            confidence = max(0.0, min(1.0, confidence))
            found[stock_id] = LinkResult(
                stock_id=stock_id,
                ticker=symbol,
                confidence=confidence,
                is_primary=bool(row.get("is_primary", False)),
                matched_via="llm",
                matched_text=None,
            )

    # --- primary vs mentioned (§5.2) for whatever tier 1/2 resolved on their
    # own; an LLM-tier result already carries its own is_primary from above ---
    if found:
        non_llm = {sid: r for sid, r in found.items() if r.matched_via != "llm"}
        if non_llm:
            # Everyone named in the headline is a primary subject - a roundup
            # ("SBI, ICICI Bank, Axis Bank all gain") genuinely has several
            # co-equal subjects, not one primary and two incidental mentions.
            # Only when nothing made it into the title does the earliest body
            # mention stand in as the single primary.
            title_hits = {
                sid for sid in non_llm
                if earliest_offset.get(sid, title_len) < title_len or sid in ambiguous_title_hit
            }
            primary_ids = title_hits or {min(non_llm, key=lambda sid: earliest_offset.get(sid, title_len))}
            for sid in primary_ids:
                found[sid] = _with_primary(found[sid], True)

    return list(found.values())


def _with_primary(result: LinkResult, is_primary: bool) -> LinkResult:
    return LinkResult(
        stock_id=result.stock_id,
        ticker=result.ticker,
        confidence=result.confidence,
        is_primary=is_primary,
        matched_via=result.matched_via,
        matched_text=result.matched_text,
    )
