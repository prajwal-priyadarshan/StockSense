import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Any

from stocksense_price_scout.refresh import MIN_COVERAGE, RefreshResult, refresh_daily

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
