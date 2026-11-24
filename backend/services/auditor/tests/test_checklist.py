import asyncio
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from stocksense_auditor.checklist import expected_migrations, run_checklist

NOW = datetime(2026, 10, 7, 9, 0, tzinfo=UTC)  # 14:30 IST, a Wednesday


class _Store:
    def __init__(self, **overrides: Any) -> None:
        self.values: dict[str, Any] = {
            "ping": True,
            "applied": set(),
            "latest_bar": date(2026, 10, 6),
            "killswitch": {"active": False, "reason": ""},
            "reconciliation": None,
            "stuck": 0,
        }
        self.values.update(overrides)

    async def ping(self) -> bool:
        return bool(self.values["ping"])

    async def applied_migrations(self) -> set[str]:
        return set(self.values["applied"])

    async def latest_bar_date(self) -> date | None:
        return self.values["latest_bar"]

    async def killswitch(self) -> dict[str, Any]:
        return dict(self.values["killswitch"])

    async def latest_reconciliation(self) -> dict[str, Any] | None:
        return self.values["reconciliation"]

    async def stuck_proposals(self, now: datetime) -> int:
        return int(self.values["stuck"])


MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"


def _run(store: _Store, **kwargs: Any) -> Any:
    applied = expected_migrations(MIGRATIONS) if "applied" not in kwargs else kwargs.pop("applied")
    store.values["applied"] = applied
    return asyncio.run(run_checklist(store, now=NOW, migrations_dir=MIGRATIONS, **kwargs))


def test_a_healthy_day_reports_ready() -> None:
    report = _run(_Store())
    assert report.ready, [c.detail for c in report.failing()]


def test_an_unreachable_database_is_not_ready_and_says_so() -> None:
    report = _run(_Store(ping=False))
    assert not report.ready
    assert [c.name for c in report.failing()] == ["database reachable"]


def test_a_missing_migration_blocks_the_day() -> None:
    applied = expected_migrations(MIGRATIONS) - {"0019_trading.sql"}
    report = _run(_Store(), applied=applied)
    assert not report.ready
    assert any("0019_trading.sql" in c.detail for c in report.failing())


def test_stale_bars_block_the_day() -> None:
    report = _run(_Store(latest_bar=date(2026, 10, 1)))
    assert not report.ready and any(c.name == "daily bars current" for c in report.failing())


def test_an_active_kill_switch_blocks_the_day_with_its_reason() -> None:
    report = _run(_Store(killswitch={"active": True, "reason": "daily loss"}))
    failing = {c.name: c.detail for c in report.failing()}
    assert "kill switch off" in failing and "daily loss" in failing["kill switch off"]


def test_open_reconciliation_mismatches_block_the_day() -> None:
    report = _run(_Store(reconciliation={"trading_allowed": False}))
    assert any(c.name == "last reconciliation clean" for c in report.failing())


def test_live_guard_failures_are_reported_without_blocking_paper_trading() -> None:
    report = _run(_Store(), live_guard_failures=["live trading is disabled in configuration"])
    assert report.ready
    assert report.live_checks and not report.live_checks[0].ok


class _FullStore(_Store):
    """The same store, answering the three newer checks."""

    def __init__(self, **overrides: Any) -> None:
        extra = {k: overrides.pop(k) for k in ("feed", "halted", "policy") if k in overrides}
        super().__init__(**overrides)
        self.feed = extra.get("feed", "connected")
        self.halted = extra.get("halted", False)
        self.policy = extra.get("policy", True)

    async def feed_status(self) -> str | None:
        return self.feed

    async def platform_halt(self) -> tuple[bool, str]:
        return self.halted, "broker outage" if self.halted else ""

    async def trading_policy_loaded(self) -> bool:
        return self.policy


def test_the_newer_checks_pass_on_a_healthy_in_session_day_and_name_each_failure() -> None:
    ok = _run(_FullStore())  # NOW is 14:30 IST on a Wednesday, inside the session
    names = {c.name for c in ok.checks}
    assert {
        "feed connected",
        "platform kill switch off",
        "trading policy and limits loaded",
    } <= names
    assert ok.ready

    down = _run(_FullStore(feed="down"))
    assert not down.ready and "feed is down" in [c.detail for c in down.failing()]
    halted = _run(_FullStore(halted=True))
    assert not halted.ready and any("broker outage" in c.detail for c in halted.failing())
    no_policy = _run(_FullStore(policy=False))
    assert not no_policy.ready


def test_a_down_feed_outside_the_session_does_not_block_and_backups_only_warn() -> None:
    global NOW
    saved = NOW
    NOW = datetime(2026, 10, 7, 20, 0, tzinfo=UTC)  # 01:30 IST the next morning: closed
    try:
        report = _run(_FullStore(feed="down", latest_bar=date(2026, 10, 7)))
    finally:
        NOW = saved
    assert report.ready  # the feed is expected to be down overnight
    assert [w.name for w in report.warnings] == ["backups current"]  # a warning, not a blocker


def _on(day: date, store: "_Store | None" = None) -> Any:
    store = store or _Store(latest_bar=date(2026, 1, 1))
    store.values["applied"] = expected_migrations(MIGRATIONS)
    now = datetime(day.year, day.month, day.day, 9, 0, tzinfo=UTC)
    return asyncio.run(run_checklist(store, now=now, migrations_dir=MIGRATIONS))


def _calendar_checks(report: Any) -> list[Any]:
    return [c for c in report.checks if c.name == "holiday calendar"]


def test_the_holiday_calendar_is_a_check_and_passes_while_it_covers_today() -> None:
    report = _run(_Store())
    [check] = _calendar_checks(report)
    assert check.ok
    assert not any(w.name == "holiday calendar" for w in report.warnings)


def test_it_warns_when_the_calendar_ends_within_sixty_days() -> None:
    report = _on(date(2026, 11, 24), _Store(latest_bar=date(2026, 11, 23)))
    [check] = _calendar_checks(report)
    assert check.ok  # still covered: a paper day must not be blocked yet
    [warning] = [w for w in report.warnings if w.name == "holiday calendar"]
    assert "2026-12-31" in warning.detail
    assert "REMAINING-WORK P-10" in warning.detail


def test_it_blocks_the_day_once_the_calendar_has_run_out() -> None:
    # After the last covered day every holiday would silently count as a trading day.
    report = _on(date(2027, 1, 5), _Store(latest_bar=date(2027, 1, 4)))
    assert not report.ready
    [check] = _calendar_checks(report)
    assert not check.ok
    assert "2026-12-31" in check.detail
