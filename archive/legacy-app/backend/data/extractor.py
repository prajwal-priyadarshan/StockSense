from __future__ import annotations

import logging
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None  # type: ignore

from config import settings

logger = logging.getLogger(__name__)

# Cap before a body ever reaches an LLM prompt (ENHANCEMENT_PLAN.md §4.3).
MAX_CHARS = 8000

_PAYWALL_MARKERS = (
    "subscribe to continue reading",
    "subscribe now to continue",
    "this is a subscriber only",
    "to read the full story, subscribe",
    "sign up to keep reading",
    "become a member to continue",
    "this content is for subscribers only",
    "this article is exclusively for our subscribers",
    "unlock this article",
)
# A short body carrying one of these phrases is almost certainly a paywall
# stub, not the real article - a long extraction that happens to mention
# "subscribe" in passing is not.
_PAYWALL_MAX_CHARS = 1200

_BOILERPLATE_LINE_PREFIXES = (
    "also read",
    "read more",
    "read also",
    "follow us on",
    "share via",
    "click here",
    "download the",
    "for more updates",
)

# Crude, dependency-free language flag - good enough to separate Hindi (or
# other Devanagari-script) bodies from the English business press that makes
# up the bulk of the registry, without pulling in langdetect.
_DEVANAGARI_START, _DEVANAGARI_END = 0x0900, 0x097F


@dataclass
class ExtractedBody:
    text: str | None
    is_paywalled: bool
    language: str


def fetch_html(url: str, timeout: int = 20) -> str | None:
    try:
        response = requests.get(url, headers={"User-Agent": settings.NEWS_USER_AGENT}, timeout=timeout)
        response.raise_for_status()
        return response.text
    except Exception:
        logger.debug("Failed to fetch %s", url, exc_info=True)
        return None


def extract_article_text(html: str) -> str | None:
    """trafilatura first, a bare `<p>` join as fallback."""
    if trafilatura is not None:
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
        if text:
            return text.strip()
    soup = BeautifulSoup(html, "html.parser")
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    joined = "\n".join(paragraph for paragraph in paragraphs if paragraph)
    return joined.strip() or None


def strip_boilerplate(text: str) -> str:
    lines = (line.strip() for line in text.splitlines())
    kept = [
        line
        for line in lines
        if line and not any(line.lower().startswith(prefix) for prefix in _BOILERPLATE_LINE_PREFIXES)
    ]
    return "\n".join(kept)


def looks_paywalled(text: str | None) -> bool:
    if not text or len(text) > _PAYWALL_MAX_CHARS:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in _PAYWALL_MARKERS)


def detect_language(text: str | None) -> str:
    if not text:
        return "en"
    sample = text[:500]
    devanagari = sum(1 for ch in sample if _DEVANAGARI_START <= ord(ch) <= _DEVANAGARI_END)
    if sample and devanagari > len(sample) * 0.15:
        return "hi"
    return "en"


def extract_body(url: str, max_chars: int = MAX_CHARS) -> ExtractedBody:
    """Fetch `url` and pull the article body out of it.

    Never raises - a fetch/parse failure just comes back as an empty body,
    so a single bad article page can't take down a batch ingest.
    """
    html = fetch_html(url)
    if not html:
        return ExtractedBody(text=None, is_paywalled=False, language="en")

    raw_text = extract_article_text(html)
    if not raw_text:
        return ExtractedBody(text=None, is_paywalled=False, language="en")

    cleaned = strip_boilerplate(raw_text)
    paywalled = looks_paywalled(cleaned)
    language = detect_language(cleaned)

    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0] + "…"

    return ExtractedBody(text=cleaned or None, is_paywalled=paywalled, language=language)
