"""A generic RSS 2.0 parser (PHASE-05 §6.2.1). Deliberately source-agnostic: it knows the RSS
schema, not any particular provider, so which feed is safe/licensed to poll is a decision made at
the call site (see the package docstring), not baked into this parser."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import httpx
from stocksense_clock import IST

_EXCHANGE_DATE = "%d-%b-%Y %H:%M:%S"


@dataclass(frozen=True)
class RssItem:
    title: str
    link: str
    description: str
    published_at: datetime | None
    source_name: str | None  # the <source> element, e.g. the publication name, when present


def _text(item: ElementTree.Element, tag: str) -> str:
    found = item.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def _parse_pub_date(raw: str) -> datetime | None:
    """RSS dates, and the day-month-year form in Indian time that exchange feeds use."""
    if not raw:
        return None
    try:
        return datetime.strptime(raw, _EXCHANGE_DATE).replace(tzinfo=IST).astimezone(UTC)
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None


def parse_rss(xml_text: str) -> list[RssItem]:
    """Every `<item>` in an RSS 2.0 document's `<channel>`. Malformed XML raises
    `ElementTree.ParseError`; a feed with zero items returns an empty list, not an error."""
    root = ElementTree.fromstring(xml_text.lstrip("\ufeff \r\n\t"))  # noqa: S314 - a feed URL you chose to poll, not untrusted user input
    items: list[RssItem] = []
    for item in root.iterfind("./channel/item"):
        source = item.find("source")
        source_name = source.text.strip() if source is not None and source.text else None
        items.append(
            RssItem(
                title=_text(item, "title"),
                link=_text(item, "link"),
                description=_text(item, "description"),
                published_at=_parse_pub_date(_text(item, "pubDate")),
                source_name=source_name,
            )
        )
    return items


async def fetch_rss(url: str, *, client: httpx.AsyncClient, timeout_seconds: float = 15.0) -> str:
    response = await client.get(url, timeout=timeout_seconds)
    response.raise_for_status()
    return response.text
