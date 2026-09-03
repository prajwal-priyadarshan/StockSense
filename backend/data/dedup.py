from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from simhash import Simhash

# Two dedup layers (ENHANCEMENT_PLAN.md §4.4). Syndicated wire copy is the
# single biggest source of noise in a market-wide crawl:
#   1. normalize_url() + NewsArticle.url's existing unique=True - exact dupes
#   2. content_fingerprint() + is_near_duplicate() - same story, different
#      outlet/URL (SimHash of the title + first 500 chars of body)

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS_EXACT = {"ref", "ref_src", "fbclid", "gclid", "igshid", "amp", "utm"}
# Empirically: identical text -> 0, a wire story lightly reworded by a
# second outlet -> ~4-8, two unrelated articles -> ~28-32 (of 64 bits). 8
# comfortably separates "same story, different phrasing" from noise.
_NEAR_DUP_HAMMING_THRESHOLD = 8


def normalize_url(url: str) -> str:
    """Strip tracking params / trailing slash / AMP suffix so re-shares of
    the same article collide on NewsArticle.url instead of inserting a
    duplicate row."""
    parts = urlsplit(url.strip())

    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith(_TRACKING_PARAM_PREFIXES) and key.lower() not in _TRACKING_PARAMS_EXACT
    ]

    path = parts.path
    if path.endswith("/amp"):
        path = path[: -len("/amp")]
    if path.endswith("/") and path != "/":
        path = path[:-1]

    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query_pairs), ""))


def content_fingerprint(title: str, body: str | None) -> str:
    """SimHash of the normalised title + first 500 chars of body, as hex.

    Empty string when there's nothing to hash from - callers should treat
    that as "no fingerprint available" rather than a real collision key.
    """
    text = f"{title or ''} {(body or '')[:500]}".strip()
    if not text:
        return ""
    return format(Simhash(text).value, "x")


def is_near_duplicate(hash_a: str | None, hash_b: str | None, threshold: int = _NEAR_DUP_HAMMING_THRESHOLD) -> bool:
    if not hash_a or not hash_b:
        return False
    try:
        return Simhash(int(hash_a, 16)).distance(Simhash(int(hash_b, 16))) <= threshold
    except (ValueError, TypeError):
        return False
