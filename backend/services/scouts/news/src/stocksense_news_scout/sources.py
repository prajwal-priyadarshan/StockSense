"""Which feeds are polled, and how a failing one is left alone.

No feed is configured by default: whether a publisher allows automated reading is the owner's call
to make, feed by feed (see `docs/DATA-SOURCES.md`)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, get_args

FeedKind = Literal["filings", "news"]
FIRST_RETRY = timedelta(minutes=5)
LONGEST_RETRY = timedelta(hours=6)


@dataclass(frozen=True)
class FeedSource:
    name: str
    kind: FeedKind  # filings are one company's own announcements; news is anyone writing about it
    url: str


def parse_feeds(setting: str | None) -> list[FeedSource]:
    """Reads `name|kind|https-url` entries separated by `;`."""
    feeds: list[FeedSource] = []
    for entry in (e.strip() for e in (setting or "").split(";")):
        if not entry:
            continue
        parts = [p.strip() for p in entry.split("|")]
        if len(parts) != 3 or not parts[0]:
            raise ValueError(f"a feed is written name|kind|url, not {entry!r}")
        name, kind, url = parts
        if kind not in get_args(FeedKind):
            raise ValueError(f"feed {name}: kind must be filings or news, not {kind!r}")
        if not url.startswith("https://"):
            raise ValueError(f"feed {name}: the address must start with https://")
        if any(f.name == name for f in feeds):
            raise ValueError(f"two feeds are called {name}")
        feeds.append(FeedSource(name, kind, url))  # type: ignore[arg-type]
    return feeds


def retry_after(consecutive_failures: int, now: datetime) -> datetime:
    """When a feed that has just failed may be tried again: twice as long after each failure."""
    doublings = min(max(consecutive_failures, 1) - 1, 16)
    delay: timedelta = min(FIRST_RETRY * 2**doublings, LONGEST_RETRY)
    return now + delay
