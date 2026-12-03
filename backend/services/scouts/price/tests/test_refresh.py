import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any

from stocksense_domain import Bar, Symbol
from stocksense_price_scout.refresh import MIN_COVERAGE, RefreshResult, refresh_daily, restated

NOW = datetime(2026, 11, 17, 11, 0, tzinfo=UTC)


def test_coverage_and_readiness() -> None:
    full = RefreshResult(date(2026, 11, 17), 50, 50, 100, ())
    thin = RefreshResult(date(2026, 11, 17), 50, 30, 100, ())
    assert full.ready and full.coverage == 1.0
    assert not thin.ready and thin.coverage < MIN_COVERAGE
    assert not RefreshResult(
        date(2026, 11, 17), 0, 0, 0, ()
    ).ready  # an empty universe is not ready


class _Conn:
    async def fetchval(self, query: str, *args: Any) -> int:
        return 2

    async def execute(self, query: str, *args: Any) -> None:
        return None

    async def fetch(self, query: str, *args: Any) -> list[Any]:
        return []  # nothing stored yet, so nothing can have been restated


class _Pool:
    @asynccontextmanager
    async def connection(self):  # type: ignore[no-untyped-def]
        yield _Conn()


class _Client:
    def __init__(self, fail_times: int = 99) -> None:
        self.fail_times = fail_times  # token 2 fails this many times, then works
        self.calls: list[int] = []

    def historical_data(self, token: int, a: Any, b: Any, interval: str) -> list[dict[str, Any]]:
        self.calls.append(token)
        if token == 2 and self.calls.count(2) <= self.fail_times:
            raise RuntimeError("broker error")
        return [
            {
                "date": "2026-11-17T00:00:00+0530",
                "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10,
            }
        ]  # fmt: skip


def test_one_failing_symbol_is_reported_and_does_not_stop_the_rest() -> None:
    client = _Client()
    result = asyncio.run(
        refresh_daily(
            client,  # type: ignore[arg-type]
            _Pool(),  # type: ignore[arg-type]
            [(1, "AAA"), (2, "BBB"), (3, "CCC")],
            as_of=date(2026, 11, 17),
            now=NOW,
            retry_delay=0,
        )
    )
    assert client.calls == [1, 2, 3, 2]  # the failure is retried once, after the others
    assert result.failed == ("BBB",)
    assert result.written == 2
    assert result.with_bar_today == 2


def test_a_symbol_that_fails_once_is_fetched_on_the_retry() -> None:
    client = _Client(fail_times=1)
    result = asyncio.run(
        refresh_daily(
            client,  # type: ignore[arg-type]
            _Pool(),  # type: ignore[arg-type]
            [(1, "AAA"), (2, "BBB"), (3, "CCC")],
            as_of=date(2026, 11, 17),
            now=NOW,
            retry_delay=0,
        )
    )
    assert client.calls == [1, 2, 3, 2]
    assert result.failed == ()
    assert result.written == 3


def _bar(day: int, close: float) -> Bar:
    start = datetime(2026, 11, day, tzinfo=UTC)
    return Bar(
        symbol=Symbol("AAA"),
        bar_start=start,
        bar_end=start + timedelta(days=1),
        open=close,
        high=close,
        low=close,
        close=close,
        volume=1,
    )


def test_a_split_restates_stored_history_and_a_small_correction_does_not() -> None:
    stored = [_bar(12, 2100.0), _bar(13, 2132.0)]
    assert restated(stored, [_bar(13, 426.4), _bar(16, 421.0)])  # a 1:5 split
    assert not restated(stored, [_bar(13, 2133.5), _bar(16, 2050.0)])  # correction, then a new day
    assert not restated([], [_bar(16, 421.0)])


class _SplitConn(_Conn):
    """One stored close of 5.0 for the session the broker now reports at 1.5."""

    async def fetch(self, query: str, *args: Any) -> list[Any]:
        start = datetime.fromisoformat("2026-11-17T00:00:00+05:30")
        row = {
            "symbol": "AAA", "bar_start": start, "bar_end": start + timedelta(days=1),
            "open": 5.0, "high": 5.0,
            "low": 5.0, "close": 5.0, "volume": 1, "vwap": None, "trades": None, "is_final": True,
        }  # fmt: skip
        return [row]

    async def fetchval(self, query: str, *args: Any) -> Any:
        if "min(bar_start)" in query:
            return datetime.fromisoformat("2026-01-01T00:00:00+05:30")
        return 1

    writes: list[str] = []

    async def execute(self, query: str, *args: Any) -> None:
        self.writes.append(query)


class _SplitPool:
    @asynccontextmanager
    async def connection(self):  # type: ignore[no-untyped-def]
        yield _SplitConn()


def test_a_restated_symbol_has_its_whole_history_rewritten() -> None:
    client = _Client()
    result = asyncio.run(
        refresh_daily(
            client,  # type: ignore[arg-type]
            _SplitPool(),  # type: ignore[arg-type]
            [(1, "AAA")],
            as_of=date(2026, 11, 17),
            now=NOW,
            retry_delay=0,
        )
    )
    assert result.restated == ("AAA",)
    assert client.calls == [1, 1]  # the recent window, then the full history
    assert _SplitConn.writes and all("DO UPDATE" in q for q in _SplitConn.writes)


class _JumpConn(_Conn):
    """Stored closes that halve between two sessions three weeks ago."""

    async def fetch(self, query: str, *args: Any) -> list[Any]:
        def row(day: str, close: float) -> dict[str, Any]:
            start = datetime.fromisoformat(f"{day}T00:00:00+05:30")
            return {
                "symbol": "AAA", "bar_start": start, "bar_end": start + timedelta(days=1),
                "open": close, "high": close, "low": close, "close": close, "volume": 1,
                "vwap": None, "trades": None, "is_final": True,
            }  # fmt: skip

        return [row("2026-10-26", 200.0), row("2026-10-27", 100.0)]


class _JumpPool:
    @asynccontextmanager
    async def connection(self):  # type: ignore[no-untyped-def]
        yield _JumpConn()


class _DatesClient(_Client):
    def __init__(self) -> None:
        super().__init__()
        self.starts: list[date] = []

    def historical_data(self, token: int, a: Any, b: Any, interval: str) -> list[dict[str, Any]]:
        self.starts.append(a)
        return super().historical_data(token, a, b, interval)


def test_a_stored_price_jump_widens_the_window_to_catch_a_late_restatement() -> None:
    client = _DatesClient()
    asyncio.run(
        refresh_daily(
            client,  # type: ignore[arg-type]
            _JumpPool(),  # type: ignore[arg-type]
            [(1, "AAA")],
            as_of=date(2026, 11, 17),
            now=NOW,
            retry_delay=0,
        )
    )
    assert client.starts == [date(2026, 10, 17)]  # ten days before the jump, not before today
