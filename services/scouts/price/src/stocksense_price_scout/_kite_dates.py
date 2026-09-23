"""Shared date parsing for Kite Connect historical-candle rows.

Kite's historical API documents timestamps as IST-local (kite.trade/docs/connect/v3/historical/).
pykiteconnect's SDK typically parses these into tz-aware `datetime` objects already, but this
defensively localizes to IST if a naive `datetime` slips through — `Bar` requires tz-aware
timestamps (`packages/domain/bars.py`), and silently trusting an unverified SDK's output here
would be exactly the kind of assumption Phase 00 flagged as needing verification before relying
on it in production.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def parse_kite_date(raw_date: Any) -> datetime:
    dt = raw_date if isinstance(raw_date, datetime) else datetime.fromisoformat(str(raw_date))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=IST)
