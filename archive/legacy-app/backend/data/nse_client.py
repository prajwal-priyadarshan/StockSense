from __future__ import annotations

import contextlib
import csv
import logging
from collections.abc import Iterator

import httpx

logger = logging.getLogger(__name__)

_BASE = "https://www.nseindia.com"
# NSE only serves its JSON APIs to a client presenting itself like a real
# browser; anything else gets a 401/403. This is public disclosure data (the
# same JSON the site's own charts and screens call) fetched with a plain GET
# and no cookie/auth bypass beyond what any browser sends on its own.
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


class NSEFetchError(RuntimeError):
    """nseindia.com couldn't be reached or answered with something unusable.

    NSE fronts its site with bot mitigation that changes without notice, so
    every caller here is best-effort by design (ENHANCEMENT_PLAN.md §4.7):
    catch this, log, and skip - never let it interrupt the rest of a run.
    """


@contextlib.contextmanager
def _session() -> Iterator[httpx.Client]:
    # A plain httpx.Client transitions to its "opened" state on the first
    # request whether or not it's used as a context manager - so the
    # handshake GET below has to happen before `with` ever calls
    # client.__enter__(), which is why this is its own contextmanager rather
    # than `with httpx.Client() as client: client.get(...)`.
    client = httpx.Client(headers=_HEADERS, timeout=15.0, follow_redirects=True)
    try:
        # The JSON endpoints below 401 unless the client already holds the
        # cookies the main site sets on a normal page load - so load it first.
        client.get(_BASE)
        yield client
    except httpx.HTTPError as exc:
        raise NSEFetchError(f"could not reach nseindia.com: {exc}") from exc
    finally:
        client.close()


def _get_json(client: httpx.Client, path: str) -> object:
    try:
        response = client.get(f"{_BASE}{path}")
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        raise NSEFetchError(f"NSE request failed for {path}: {exc}") from exc
    except ValueError as exc:
        raise NSEFetchError(f"NSE returned non-JSON for {path}: {exc}") from exc


def _find_symbol_rows(payload: object) -> list[dict]:
    """Pull out any list of row-dicts that look like securities.

    NSE nests the actual rows differently per endpoint (`data`, a per-index
    key, etc.) and that nesting has drifted before without notice. Walking
    the payload for "a list of dicts that carry a symbol field" is more
    resilient to that drift than hardcoding one key path.
    """
    found: list[dict] = []

    def _walk(node: object) -> None:
        if isinstance(node, list):
            if node and all(isinstance(item, dict) and ("symbol" in item or "symbol_x" in item) for item in node):
                found.extend(node)
            else:
                for item in node:
                    _walk(item)
        elif isinstance(node, dict):
            for value in node.values():
                _walk(value)

    _walk(payload)
    return found


def fetch_announcements(limit: int = 30) -> list[dict]:
    with _session() as client:
        payload = _get_json(client, "/api/corporate-announcements?index=equities")
    if not isinstance(payload, list):
        logger.warning("NSE announcements: unexpected payload shape %s", type(payload))
        return []
    return payload[:limit]


def fetch_most_active(limit: int = 20) -> list[dict]:
    with _session() as client:
        payload = _get_json(client, "/api/live-analysis-most-active-securities?index=volume")
    return _find_symbol_rows(payload)[:limit]


def fetch_variations(direction: str, limit: int = 20) -> list[dict]:
    """direction: "gainers" or "loosers" (NSE's own param spelling)."""
    with _session() as client:
        payload = _get_json(client, f"/api/live-analysis-variations?index={direction}")
    return _find_symbol_rows(payload)[:limit]


def fetch_52week(direction: str, limit: int = 20) -> list[dict]:
    """direction: "high" or "low"."""
    path = "/api/live-analysis-data-52weekhighstock" if direction == "high" else "/api/live-analysis-data-52weeklowstock"
    with _session() as client:
        payload = _get_json(client, path)
    return _find_symbol_rows(payload)[:limit]


# NSE's own bulk equity-list CSV (nsearchives.nseindia.com/content/equity/EQUITY_L.csv,
# formerly on archives.nseindia.com) 404s as of this writing - the path has
# moved before without notice and doing so again is exactly the kind of drift
# §4.7 warns about. NSE Indices Ltd's own Nifty 500 constituent list is used
# instead (ENHANCEMENT_PLAN.md §5.1's "full exchange list" on-ramp): it's an
# official NSE-group publication, free, needs no cookie handshake, and covers
# the names that actually show up in market news - unlike the ~2000-row full
# list, this one doesn't need re-verification every time NSE reshuffles its
# frontend. BSE's equivalent is skipped for the same reason bse_announcements
# was deferred in Phase 1: its full-list API shape isn't verified.
_NIFTY500_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"


def fetch_nifty500_list() -> list[dict]:
    """Each row: company_name, sector, symbol, isin."""
    with httpx.Client(headers=_HEADERS, timeout=20.0, follow_redirects=True) as client:
        try:
            response = client.get(_NIFTY500_URL)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise NSEFetchError(f"could not fetch Nifty 500 list: {exc}") from exc

    reader = csv.DictReader(response.text.splitlines())
    rows: list[dict] = []
    for record in reader:
        symbol = (record.get("Symbol") or "").strip().upper()
        if not symbol:
            continue
        rows.append(
            {
                "company_name": (record.get("Company Name") or "").strip(),
                "sector": (record.get("Industry") or "").strip() or None,
                "symbol": symbol,
                "isin": (record.get("ISIN Code") or "").strip() or None,
            }
        )
    return rows
