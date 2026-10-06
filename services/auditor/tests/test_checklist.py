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


MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "migrations"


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
