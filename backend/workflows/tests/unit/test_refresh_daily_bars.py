"""The daily-bar refresh activity: a closed day still heals bars missed while the stack was off."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Any

import pytest
from stocksense_price_scout.refresh import RefreshResult
from stocksense_workflows import activities

HOLIDAY = "2026-11-24"  # Guru Nanak Jayanti, in the repo's holiday calendar
WEEKEND = "2026-11-22"  # a Sunday
TRADING_DAY = "2026-11-23"  # a Monday


class _Pool:
    async def open(self) -> None: ...

    async def close(self) -> None: ...


class _Calls:
    def __init__(self, written: int = 300, coverage: int = 50, fail_login: bool = False) -> None:
        self.refreshed: list[date] = []
        self._written = written
        self._coverage = coverage
        self._fail_login = fail_login

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def build_client(settings: Any, now: Any) -> tuple[object, int]:
            if self._fail_login:
                raise ConnectionError("Connection reset by peer")
            return object(), 1

        async def load_universe(pool: Any, name: str, now: Any) -> list[tuple[int, str]]:
            return [(1, "INFY"), (2, "TCS")]

        async def refresh_daily(
            client: Any, pool: Any, universe: Any, *, as_of: date, now: Any, lookback_days: int = 10
        ) -> RefreshResult:
            self.refreshed.append(as_of)
            return RefreshResult(as_of, 50, self._coverage, self._written, ())

        monkeypatch.setattr(activities, "_settings", lambda: type("S", (), {"postgres_dsn": ""})())
        monkeypatch.setattr(activities, "PostgresPool", lambda dsn: _Pool())
        monkeypatch.setattr(activities, "build_client", build_client)
        monkeypatch.setattr(activities, "load_universe", load_universe)
        monkeypatch.setattr(activities, "refresh_daily", refresh_daily)


class _Clock:
    """A scheduled run that fires late: 16:00 IST on the holiday."""

    def now(self) -> datetime:
        return datetime(2026, 11, 24, 10, 30, tzinfo=UTC)


def _run(as_of: str | None) -> dict[str, Any]:
    return asyncio.run(activities.refresh_daily_bars(as_of))


def test_a_scheduled_run_on_a_closed_day_still_refreshes_recent_bars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The schedule starts the workflow with no date, so the activity uses the day it runs on. A run
    # delayed onto a holiday must still heal the sessions missed while the stack was off.
    calls = _Calls(coverage=0)  # nobody has a bar for a closed day, and that must not matter
    calls.install(monkeypatch)
    monkeypatch.setattr(activities, "LiveClock", _Clock)
    result = _run(None)
    assert result["skipped"] == "not a trading day"
    assert result["healed"] == 300
    assert calls.refreshed == [date.fromisoformat(HOLIDAY)]


@pytest.mark.parametrize("closed_day", [HOLIDAY, WEEKEND])
def test_a_run_for_an_explicit_closed_day_is_a_clean_no_op(
    monkeypatch: pytest.MonkeyPatch, closed_day: str
) -> None:
    # A deliberate request for a closed day must not log in to the broker.
    calls = _Calls()
    calls.install(monkeypatch)
    result = _run(closed_day)
    assert result == {"as_of": closed_day, "skipped": "not a trading day"}
    assert calls.refreshed == []


def test_a_broker_failure_on_a_scheduled_closed_day_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _Calls(fail_login=True).install(monkeypatch)
    monkeypatch.setattr(activities, "LiveClock", _Clock)
    result = _run(None)
    assert result["skipped"] == "not a trading day"
    assert result["healed"] == 0
    assert "Connection reset" in result["heal_error"]


def test_a_trading_day_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _Calls()
    calls.install(monkeypatch)
    result = _run(TRADING_DAY)
    assert "skipped" not in result
    assert result["written"] == 300
    assert calls.refreshed == [date.fromisoformat(TRADING_DAY)]


def test_a_scheduled_run_on_a_closed_day_still_heals_missed_bars(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _Calls()
    calls.install(monkeypatch)
    monkeypatch.setattr(activities, "LiveClock", _Clock)
    result = asyncio.run(activities.refresh_daily_bars(HOLIDAY, True))
    assert result["skipped"] == "not a trading day" and result["healed"] == 300


def test_a_closed_day_stays_a_no_op_when_the_record_store_cannot_be_opened(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _Calls()
    calls.install(monkeypatch)

    class _Unreachable:
        async def open(self) -> None:
            raise OSError("database unreachable")

        async def close(self) -> None: ...

    monkeypatch.setattr(activities, "PostgresPool", lambda dsn: _Unreachable())
    result = asyncio.run(activities.refresh_daily_bars(HOLIDAY))
    assert result == {"as_of": HOLIDAY, "skipped": "not a trading day"}
    assert calls.refreshed == []
