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
from datetime import UTC, date, datetime, time, timedelta
from importlib import resources
from zoneinfo import ZoneInfo

from stocksense_domain import MarketSessionState

IST = ZoneInfo("Asia/Kolkata")

_PRE_OPEN_START = time(9, 0)
_PRE_OPEN_END = time(9, 15)
_NORMAL_END = time(15, 30)
_CLOSING_END = time(15, 40)
_POST_CLOSE_END = time(16, 0)

NORMAL_OPEN = _PRE_OPEN_END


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


def minute_of_session(at_utc: datetime) -> int:
    """Whole minutes elapsed since the normal session's 09:15 IST open, for an instant within (or
    after) that session on the same IST calendar day. Used to bucket intraday features (e.g. the
    volume profile, PHASE-02 §6.5.3) by time-of-day so they're comparable across sessions.

    Not calendar-aware (doesn't check weekends/holidays) — callers that need "is this actually a
    trading session" should check `session_state` first.
    """
    if at_utc.tzinfo is None:
        raise ValueError("at_utc must be timezone-aware")
    at_ist = at_utc.astimezone(IST)
    open_ist = at_ist.replace(
        hour=NORMAL_OPEN.hour, minute=NORMAL_OPEN.minute, second=0, microsecond=0
    )
    return max(0, int((at_ist - open_ist).total_seconds() // 60))


def previous_trading_day(d: date, holidays: frozenset[date]) -> date:
    """The most recent NSE trading day strictly before `d` (skips weekends and holidays)."""
    prev = d - timedelta(days=1)
    while prev.weekday() >= 5 or prev in holidays:
        prev -= timedelta(days=1)
    return prev


def price_session_date(at_utc: datetime, holidays: frozenset[date]) -> date:
    """The trading day a price seen at `at_utc` belongs to: that IST day once its pre-open has
    started, otherwise (weekend, holiday, early morning) the trading day before it."""
    if at_utc.tzinfo is None:
        raise ValueError("at_utc must be timezone-aware")
    at_ist = at_utc.astimezone(IST)
    day = at_ist.date()
    if day.weekday() < 5 and day not in holidays and at_ist.time() >= _PRE_OPEN_START:
        return day
    return previous_trading_day(day, holidays)


def sessions_between(start: date, end: date, holidays: frozenset[date]) -> int:
    """Trading sessions after `start` up to and including `end`: 0 when they are the same day or
    `end` is earlier. This is the "age in sessions" of something that happened on `start`, seen
    on `end`. Weekends and holidays do not count."""
    if end <= start:
        return 0
    count = 0
    day = start
    while day < end:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in holidays:
            count += 1
    return count


def trading_session_window(d: date, holidays: frozenset[date]) -> tuple[datetime, datetime] | None:
    """The normal session's `(open, close)` as UTC instants for IST calendar day `d`, or `None`
    if `d` is a weekend or holiday.

    Unlike `session_state` (which answers "what's the state *right now*"), the session recorder
    (PHASE-02 §6.10) needs to know a whole day's window up front, before the session has started.
    """
    if d.weekday() >= 5 or d in holidays:
        return None
    open_ist = datetime.combine(d, NORMAL_OPEN, tzinfo=IST)
    close_ist = datetime.combine(d, _NORMAL_END, tzinfo=IST)
    return open_ist.astimezone(UTC), close_ist.astimezone(UTC)
