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

from stocksense_clock import IST, calendar_covered_through, load_holidays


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
    # Things worth knowing that do not stop a paper day (for example, no backup is configured).
    warnings: tuple[CheckResult, ...] = field(default_factory=tuple)

    def failing(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.ok]


class ChecklistStore(Protocol):
    async def ping(self) -> bool: ...
    async def applied_migrations(self) -> set[str]: ...
    async def latest_bar_date(self) -> date | None: ...
    async def killswitch(self) -> dict[str, Any]: ...
    async def latest_reconciliation(self) -> dict[str, Any] | None: ...
    async def stuck_proposals(self, now: datetime) -> int: ...

    # The next three are optional: a store that does not have them skips those checks.
    async def feed_status(self) -> str | None: ...
    async def platform_halt(self) -> tuple[bool, str] | None: ...
    async def trading_policy_loaded(self) -> bool | None: ...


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
    checks.append(_calendar_check(today))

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

        await _extra_checks(store, now, checks)

    live = tuple(
        CheckResult("live guard", False, failure) for failure in (live_guard_failures or [])
    )
    ready = all(c.ok for c in checks)
    warnings = (
        *_calendar_warning(today),
        CheckResult(
            "backups current",
            False,
            "no backup is configured, so nothing is recoverable if the database is lost "
            "(REMAINING-WORK I-25)",
        ),
    )
    return ReadyReport(ready=ready, checks=tuple(checks), live_checks=live, warnings=warnings)


# A calendar that ends soon is worth saying so; one that has ended stops the day.
CALENDAR_WARN_DAYS = 60


def _calendar_check(today: date) -> CheckResult:
    """Past the last day the bundled NSE holiday list covers, every holiday would count as a
    trading day, so the day does not start until the next year's list is added (P-10)."""
    through = calendar_covered_through()
    if today <= through:
        return CheckResult("holiday calendar", True, f"covers every day through {through}")
    return CheckResult(
        "holiday calendar",
        False,
        f"ends {through}: add the new year's NSE holidays to packages/clock "
        "(data/holidays.json); until then a holiday would count as a trading day",
    )


def _calendar_warning(today: date) -> tuple[CheckResult, ...]:
    through = calendar_covered_through()
    remaining = (through - today).days
    if 0 <= remaining <= CALENDAR_WARN_DAYS:
        return (
            CheckResult(
                "holiday calendar",
                False,
                f"ends {through} ({remaining} days): add the new year's NSE holidays "
                "(REMAINING-WORK P-10)",
            ),
        )
    return ()


_FEED_SESSIONS = frozenset({"pre_open", "normal", "closing"})


async def _extra_checks(store: Any, now: datetime, checks: list[CheckResult]) -> None:
    """Feed connected, platform switch off, trading policy loaded (PHASE-08 §9, I-16). Each is
    skipped when the store cannot answer it, so older stores keep working."""
    from stocksense_clock import session_state

    feed = getattr(store, "feed_status", None)
    status = await feed() if callable(feed) else None
    if status is not None:
        in_session = session_state(now, load_holidays()).value in _FEED_SESSIONS
        if not in_session:
            checks.append(CheckResult("feed connected", True, f"{status}; outside the session"))
        else:
            checks.append(CheckResult("feed connected", status == "connected", f"feed is {status}"))
    halt_fn = getattr(store, "platform_halt", None)
    halt = await halt_fn() if callable(halt_fn) else None
    if halt is not None:
        halted, reason = halt
        checks.append(
            CheckResult(
                "platform kill switch off", not halted, "off" if not halted else f"on: {reason}"
            )
        )
    policy_fn = getattr(store, "trading_policy_loaded", None)
    loaded = await policy_fn() if callable(policy_fn) else None
    if loaded is not None:
        checks.append(
            CheckResult(
                "trading policy and limits loaded",
                loaded,
                "loaded" if loaded else "no policy row: trading is off for this workspace",
            )
        )


class PostgresChecklistStore:
    """The checklist's view of the live database."""

    def __init__(self, pool: Any, redis: Any = None, ctx: Any = None) -> None:
        self._pool = pool
        self._redis = redis  # for the feed and the platform switch; optional
        self._ctx = ctx  # the workspace whose policy is checked; optional

    async def feed_status(self) -> str | None:
        """None means it cannot be known here (no Redis given), so the check is skipped."""
        if self._redis is None:
            return None
        fields: dict[str, str] = await self._redis.hgetall("status:feed")
        return fields.get("status", "unknown")

    async def platform_halt(self) -> tuple[bool, str] | None:
        if self._redis is None:
            return None
        from stocksense_trading.platform_switch import read_platform_switch

        state = await read_platform_switch(self._redis)
        return state.active, state.reason

    async def trading_policy_loaded(self) -> bool | None:
        if self._ctx is None:
            return None
        from stocksense_data_access import TradingRepository

        return await TradingRepository(self._pool).get_policy(self._ctx) is not None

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
