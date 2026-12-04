"""The broker returns today's daily candle while the market is still trading. A stored bar is never
overwritten, so an unfinished one must never be stored."""

import asyncio
from datetime import UTC, date, datetime
from typing import Any

from stocksense_clock import IST
from stocksense_domain import Symbol
from stocksense_price_scout.backfill_daily import fetch_daily_bars


class _Client:
    def historical_data(self, *args: Any) -> list[dict[str, Any]]:
        return [
            {"date": f"2026-12-{day:02d}T00:00:00+05:30", "open": 1.0, "high": 2.0, "low": 0.5,
             "close": 1.5, "volume": 10}
            for day in (3, 4)
        ]  # fmt: skip


def _sessions(now: datetime) -> list[str]:
    bars = asyncio.run(
        fetch_daily_bars(
            _Client(),  # type: ignore[arg-type]
            1,
            Symbol("INFY"),
            date(2026, 12, 3),
            date(2026, 12, 4),
            now,
        )
    )
    return [bar.bar_start.astimezone(IST).date().isoformat() for bar in bars]


def test_todays_bar_is_dropped_while_the_session_is_unfinished() -> None:
    mid_session = datetime(2026, 12, 4, 6, 12, tzinfo=UTC)  # 11:42 IST
    just_closed = datetime(2026, 12, 4, 10, 5, tzinfo=UTC)  # 15:35 IST, closing prices unsettled
    assert _sessions(mid_session) == ["2026-12-03"]
    assert _sessions(just_closed) == ["2026-12-03"]


def test_todays_bar_is_kept_once_the_session_has_settled() -> None:
    evening = datetime(2026, 12, 4, 10, 30, tzinfo=UTC)  # 16:00 IST
    assert _sessions(evening) == ["2026-12-03", "2026-12-04"]
