"""NSE equity trading-session calendar (docs/research/exchange-data.md, V14).

Session windows are IST wall-clock times:

| Session      | Window        |
|--------------|---------------|
| Pre-open     | 09:00 - 09:15 |
| Normal       | 09:15 - 15:30 |
| Closing      | 15:30 - 15:40 |
| Post-close   | 15:40 - 16:00 |

Weekends and holidays are always CLOSED. Special circular-announced sessions (Muhurat Trading,
disaster-recovery drills) are out of scope for this generic calendar.
"""

from __future__ import annotations

import json
from datetime import date, datetime, time
from importlib import resources
from zoneinfo import ZoneInfo

from stocksense_domain import MarketSessionState

IST = ZoneInfo("Asia/Kolkata")

_PRE_OPEN_START = time(9, 0)
_PRE_OPEN_END = time(9, 15)
_NORMAL_END = time(15, 30)
_CLOSING_END = time(15, 40)
_POST_CLOSE_END = time(16, 0)


def load_holidays() -> frozenset[date]:
    """Load the bundled NSE equity holiday list (`data/holidays.json` has provenance/caveats)."""
    raw = resources.files("stocksense_clock").joinpath("data", "holidays.json").read_text()
    payload = json.loads(raw)
    return frozenset(date.fromisoformat(entry["date"]) for entry in payload["holidays"])


def session_state(at_utc: datetime, holidays: frozenset[date]) -> MarketSessionState:
    """The NSE equity session state at a UTC instant, given a holiday calendar."""
    if at_utc.tzinfo is None:
        raise ValueError("at_utc must be timezone-aware")

    at_ist = at_utc.astimezone(IST)
    if at_ist.weekday() >= 5 or at_ist.date() in holidays:
        return MarketSessionState.CLOSED

    t = at_ist.time()
    if _PRE_OPEN_START <= t < _PRE_OPEN_END:
        return MarketSessionState.PRE_OPEN
    if _PRE_OPEN_END <= t < _NORMAL_END:
        return MarketSessionState.NORMAL
    if _NORMAL_END <= t < _CLOSING_END:
        return MarketSessionState.CLOSING
    if _CLOSING_END <= t < _POST_CLOSE_END:
        return MarketSessionState.POST_CLOSE
    return MarketSessionState.CLOSED
