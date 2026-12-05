"""The day's change is measured against the close of the session before the price's own session."""

import asyncio
from datetime import date, datetime, time, timedelta

from stocksense_clock import IST
from stocksense_domain import Bar, Symbol
from stocksense_gateway.quotes import build_quote
from stocksense_schemas import QuoteModel

WEDNESDAY = date(2026, 12, 2)
THURSDAY = date(2026, 12, 3)
FRIDAY = date(2026, 12, 4)
SATURDAY = date(2026, 12, 5)
MONDAY = date(2026, 12, 7)
CLOSES = {WEDNESDAY: 1156.0, THURSDAY: 1151.8, FRIDAY: 1171.3}


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=IST)


class _Bars:
    def __init__(self, closes: dict[date, float]) -> None:
        self._closes = closes

    async def read_bars(
        self, interval: str, symbol: Symbol, start: datetime, end: datetime
    ) -> list[Bar]:
        return [
            Bar(
                symbol=symbol,
                bar_start=_at(day, 0),
                bar_end=_at(day, 0) + timedelta(days=1),
                open=close,
                high=close,
                low=close,
                close=close,
                volume=500,
            )
            for day, close in self._closes.items()
            if start <= _at(day, 0) <= end
        ]


class _Live:
    def __init__(self, fields: dict[str, str]) -> None:
        self._fields = fields

    async def get_quote(self, symbol: str) -> dict[str, str]:
        return self._fields


class _State:
    def __init__(self, closes: dict[date, float], live: dict[str, str]) -> None:
        self.bars_repo = _Bars(closes)
        self.live_state = _Live(live)


def _live(ltp: float, received: datetime | None) -> dict[str, str]:
    fields = {"ltp": str(ltp), "volume": "1000"}
    if received is not None:
        fields["recv_ts"] = received.isoformat()
    return fields


def _quote(closes: dict[date, float], live: dict[str, str], now: datetime) -> QuoteModel:
    quote = asyncio.run(build_quote(_State(closes, live), "INFY", now))
    assert quote is not None
    return quote


def test_a_weekend_live_quote_shows_the_last_sessions_change() -> None:
    quote = _quote(CLOSES, _live(1171.3, _at(SATURDAY, 10, 47)), _at(SATURDAY, 11))
    assert quote.price_source == "live"
    assert quote.change == 19.5 and quote.change_pct == 1.69


def test_a_quote_cached_on_friday_still_shows_fridays_change_on_saturday() -> None:
    quote = _quote(CLOSES, _live(1171.3, _at(FRIDAY, 15, 29)), _at(SATURDAY, 11))
    assert quote.change == 19.5


def test_a_normal_trading_day_changes_against_yesterdays_close() -> None:
    quote = _quote(CLOSES, _live(1180.0, _at(MONDAY, 11)), _at(MONDAY, 11))
    assert quote.change == 8.7 and quote.change_pct == 0.74


def test_todays_own_daily_bar_is_not_the_previous_close() -> None:
    quote = _quote(CLOSES, _live(1171.3, _at(FRIDAY, 15, 35)), _at(FRIDAY, 18))
    assert quote.change == 19.5


def test_before_the_open_the_price_still_belongs_to_the_last_session() -> None:
    quote = _quote(CLOSES, _live(1171.3, _at(MONDAY, 8)), _at(MONDAY, 8))
    assert quote.change == 19.5


def test_a_holiday_quote_belongs_to_the_session_before_the_holiday() -> None:
    # 25 December 2026 (Christmas, a Friday) is in the bundled NSE holiday list.
    closes = {date(2026, 12, 23): 100.0, date(2026, 12, 24): 102.0}
    day = date(2026, 12, 25)
    quote = _quote(closes, _live(102.0, _at(day, 11)), _at(day, 11))
    assert quote.change == 2.0


def test_a_live_quote_without_a_receive_time_is_dated_by_now() -> None:
    quote = _quote(CLOSES, _live(1171.3, None), _at(SATURDAY, 11))
    assert quote.change == 19.5


def test_without_a_live_quote_a_weekend_shows_the_last_close_and_its_change() -> None:
    quote = _quote(CLOSES, {}, _at(SATURDAY, 11))
    assert quote.price_source == "close" and quote.ltp == 1171.3
    assert quote.change == 19.5 and quote.change_pct == 1.69
