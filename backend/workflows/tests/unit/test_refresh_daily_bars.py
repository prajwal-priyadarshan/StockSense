"""The daily-bar refresh activity: a closed day still heals bars missed while the stack was off."""

from __future__ import annotations

import asyncio
from datetime import date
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


def _run(as_of: str) -> dict[str, Any]:
    return asyncio.run(activities.refresh_daily_bars(as_of))


@pytest.mark.parametrize("closed_day", [HOLIDAY, WEEKEND])
def test_a_closed_day_still_refreshes_recent_bars_and_is_still_skipped(
    monkeypatch: pytest.MonkeyPatch, closed_day: str
) -> None:
    calls = _Calls(coverage=0)  # nobody has a bar for a closed day, and that must not matter
    calls.install(monkeypatch)
    result = _run(closed_day)
    assert result["skipped"] == "not a trading day"
    assert result["healed"] == 300
    assert calls.refreshed == [date.fromisoformat(closed_day)]


def test_a_broker_failure_on_a_closed_day_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _Calls(fail_login=True).install(monkeypatch)
    result = _run(HOLIDAY)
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
