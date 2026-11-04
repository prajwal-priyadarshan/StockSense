"""The pre-session checklist (PHASE-08 §9). It reports ready only when every required check passes,
and it names each failing check, so a day never starts on a silent problem.

Paper trading needs the database, migrations, current bars, a clean kill switch and clean
reconciliation. Live trading needs the live guards as well, and those are reported separately so a
paper day is not blocked by a live setting that is off on purpose.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from stocksense_clock import IST, load_holidays


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class ReadyReport:
    ready: bool
    checks: tuple[CheckResult, ...]
    live_checks: tuple[CheckResult, ...] = field(default_factory=tuple)

    def failing(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.ok]


class ChecklistStore(Protocol):
    async def ping(self) -> bool: ...
    async def applied_migrations(self) -> set[str]: ...
    async def latest_bar_date(self) -> date | None: ...
    async def killswitch(self) -> dict[str, Any]: ...
    async def latest_reconciliation(self) -> dict[str, Any] | None: ...
    async def stuck_proposals(self, now: datetime) -> int: ...


def expected_migrations(directory: Path) -> set[str]:
    return {p.name for p in directory.glob("*.sql")}


async def run_checklist(
    store: ChecklistStore,
    *,
    now: datetime,
    migrations_dir: Path,
    live_guard_failures: list[str] | None = None,
) -> ReadyReport:
    holidays = load_holidays()
    today = now.astimezone(IST).date()
    checks: list[CheckResult] = []

    reachable = await store.ping()
    checks.append(
        CheckResult("database reachable", reachable, "SELECT 1" if reachable else "no response")
    )

    if reachable:
        applied = await store.applied_migrations()
        missing = sorted(expected_migrations(migrations_dir) - applied)
        checks.append(
            CheckResult(
                "migrations applied",
                not missing,
                "all applied" if not missing else f"not applied: {', '.join(missing)}",
            )
        )
        previous = _previous_trading_day(today, holidays)
        latest = await store.latest_bar_date()
        current = latest is not None and latest >= previous
        checks.append(
            CheckResult(
                "daily bars current",
                current,
                f"latest bar {latest} against the previous trading day {previous}",
            )
        )
        kill = await store.killswitch()
        checks.append(
            CheckResult(
                "kill switch off",
                not kill.get("active", True),
                "off" if not kill.get("active") else f"on: {kill.get('reason', '')}",
            )
        )
        recon = await store.latest_reconciliation()
        clean = recon is None or bool(recon["trading_allowed"])
        checks.append(
            CheckResult(
                "last reconciliation clean",
                clean,
                "no reconciliation yet"
                if recon is None
                else "clean"
                if clean
                else "mismatches open",
            )
        )
        stuck = await store.stuck_proposals(now)
        checks.append(
            CheckResult(
                "no stale approvals",
                stuck == 0,
                f"{stuck} proposal(s) past their deadline still awaiting approval",
            )
        )

    live = tuple(
        CheckResult("live guard", False, failure) for failure in (live_guard_failures or [])
    )
    ready = all(c.ok for c in checks)
    return ReadyReport(ready=ready, checks=tuple(checks), live_checks=live)


class PostgresChecklistStore:
    """The checklist's view of the live database."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def ping(self) -> bool:
        async with self._pool.connection() as conn:
            return bool(await conn.fetchval("SELECT 1") == 1)

    async def applied_migrations(self) -> set[str]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch("SELECT filename FROM ledger.schema_migrations")
        return {str(r["filename"]) for r in rows}

    async def latest_bar_date(self) -> date | None:
        async with self._pool.connection() as conn:
            value = await conn.fetchval("SELECT MAX(bar_start) FROM market.bars_1d")
        return value.astimezone(IST).date() if value else None

    async def killswitch(self) -> dict[str, Any]:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow("SELECT active, reason FROM trading.killswitch WHERE id = 1")
        return dict(row) if row else {"active": True, "reason": "kill switch row missing"}

    async def latest_reconciliation(self) -> dict[str, Any] | None:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT trading_allowed FROM trading.reconciliations "
                "ORDER BY known_time DESC LIMIT 1"
            )
        return dict(row) if row else None

    async def stuck_proposals(self, now: datetime) -> int:
        async with self._pool.connection() as conn:
            value = await conn.fetchval(
                "SELECT COUNT(*) FROM trading.proposals WHERE state = 'awaiting_approval' "
                "AND expires_at < $1",
                now,
            )
        return int(value or 0)


def _previous_trading_day(day: date, holidays: frozenset[date]) -> date:
    candidate = day - timedelta(days=1)
    while candidate.weekday() >= 5 or candidate in holidays:
        candidate -= timedelta(days=1)
    return candidate
