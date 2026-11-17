"""The runtime login roles (REMAINING-WORK A-18): neither is a superuser, both are subject to
row-level security, and their privileges follow the table classes. Connects as the real logins
created by scripts/create_login_roles."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import asyncpg
import pytest
from stocksense_data_access import BarsRepository, PostgresPool, WatchlistRepository
from stocksense_domain import Bar, Symbol

from tests.integration.conftest import TENANT_A, TENANT_B, USER, _admin, _ctx, run

SCHEMAS = ("app", "ledger", "market", "docs", "trading", "tenant", "platform")


def test_the_login_roles_are_not_superusers_and_do_not_bypass_rls(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def check(conn: asyncpg.Connection) -> None:
        for role in ("stocksense_api", "stocksense_worker"):
            r = await conn.fetchrow(
                "SELECT rolsuper, rolbypassrls, rolcanlogin, rolcreaterole, rolcreatedb "
                "FROM pg_roles WHERE rolname = $1",
                role,
            )
            assert r is not None and r["rolcanlogin"]
            assert not (
                r["rolsuper"] or r["rolbypassrls"] or r["rolcreaterole"] or r["rolcreatedb"]
            )

    run(_admin(scratch_dsn, check))


def test_every_table_and_view_has_the_privileges_its_class_implies(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def check(conn: asyncpg.Connection) -> list[str]:
        rows = await conn.fetch(
            "SELECT n.nspname AS s, c.relname AS t, c.relkind AS k, "
            "obj_description(c.oid, 'pg_class') AS cls FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind IN ('r', 'p', 'v') AND NOT c.relispartition AND n.nspname = ANY($1)",
            list(SCHEMAS),
        )
        problems: list[str] = []

        async def has(role: str, rel: str, priv: str) -> bool:
            return bool(
                await conn.fetchval("SELECT has_table_privilege($1, $2, $3)", role, rel, priv)
            )

        for r in rows:
            rel = f"{r['s']}.{r['t']}"
            if r["k"] == "v":
                for role in ("stocksense_api", "stocksense_worker"):
                    if not await has(role, rel, "SELECT"):
                        problems.append(f"{role} cannot read view {rel}")
            elif r["cls"] == "class: T":
                for role in ("stocksense_api", "stocksense_worker"):
                    for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                        if not await has(role, rel, priv):
                            problems.append(f"{role} lacks {priv} on {rel}")
            elif r["cls"] == "class: S":
                if not await has("stocksense_api", rel, "SELECT"):
                    problems.append(f"api cannot read {rel}")
                for priv in ("INSERT", "UPDATE", "DELETE"):
                    if await has("stocksense_api", rel, priv):
                        problems.append(f"api must not {priv} shared table {rel}")
                    if not await has("stocksense_worker", rel, priv):
                        problems.append(f"worker lacks {priv} on {rel}")
            elif r["cls"] == "class: P" and rel not in {
                "platform.audit_log",
                "platform.plans",
                "platform.tenants",
                "platform.users",
            }:
                for role in ("stocksense_api", "stocksense_worker"):
                    if await has(role, rel, "SELECT"):
                        problems.append(f"{role} must not read platform table {rel}")
        return problems

    assert run(_admin(scratch_dsn, check)) == []


def _bar() -> Bar:
    start = datetime(2026, 11, 2, 4, 0, tzinfo=UTC)
    return Bar(
        symbol=Symbol("RTEST"),
        bar_start=start,
        bar_end=start + timedelta(days=1),
        open=1.0,
        high=2.0,
        low=0.5,
        close=1.5,
        volume=10,
    )


def test_the_worker_writes_shared_data_and_the_api_can_only_read_it(logins: dict[str, str]) -> None:
    async def go() -> None:
        worker, api = PostgresPool(logins["worker"]), PostgresPool(logins["api"])
        await worker.open()
        await api.open()
        try:
            await BarsRepository(worker).write_bar("1d", _bar())
            read = await BarsRepository(api).read_bars(
                "1d", Symbol("RTEST"), _bar().bar_start, _bar().bar_end
            )
            assert [b.close for b in read] == [1.5]
            with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                await BarsRepository(api).write_bar("1d", _bar())
            # the continuous aggregates over class S bars are readable by the api role
            async with api.connection() as conn:
                await conn.fetchval("SELECT count(*) FROM market.bars_5m")
        finally:
            await worker.close()
            await api.close()

    run(go())


def test_row_level_security_applies_to_the_runtime_logins(logins: dict[str, str]) -> None:
    """The check that makes the whole design real: through the actual logins, one tenant cannot
    see another's rows, and a query without a tenant fails."""

    async def go() -> None:
        for key in ("api", "worker"):
            pool = PostgresPool(logins[key])
            await pool.open()
            try:
                repo = WatchlistRepository(pool)
                now = datetime(2026, 11, 2 if key == "api" else 3, tzinfo=UTC)
                await repo.set_watchlist(_ctx(TENANT_A), USER, [f"{key.upper()}X"], now)
                assert await repo.current(_ctx(TENANT_B), USER, now) == []
                assert await repo.current(_ctx(TENANT_A), USER, now) == [f"{key.upper()}X"]
                async with pool.connection() as conn:
                    with pytest.raises(
                        (
                            asyncpg.exceptions.UndefinedObjectError,
                            asyncpg.exceptions.InvalidTextRepresentationError,
                        )
                    ):
                        await conn.fetchval("SELECT count(*) FROM app.watchlists")
            finally:
                await pool.close()

    run(go())


def test_the_runtime_logins_cannot_touch_migration_state_or_alter_roles(
    logins: dict[str, str],
) -> None:
    async def go() -> None:
        for key in ("api", "worker"):
            conn = await asyncpg.connect(logins[key])
            try:
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.fetchval("SELECT count(*) FROM ledger.schema_migrations")
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute("ALTER ROLE stocksense_api BYPASSRLS")
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute("ALTER TABLE trading.orders DISABLE ROW LEVEL SECURITY")
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute("CREATE TABLE app.sneaky (x int)")
            finally:
                await conn.close()

    run(go())
