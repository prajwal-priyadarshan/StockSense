"""The tenancy lint (REMAINING-WORK A-17, A-62 to A-63, A-18, A-19): enumerates the real schema and
fails if a class T table lacks tenant_id, forced RLS or a complete policy, if a class S table gains
tenant_id, if any table is unclassified, or if an index does not lead with tenant_id. Then proves
isolation as a restricted login role, because a superuser would bypass RLS and prove nothing."""

from __future__ import annotations

from typing import TypeVar

import asyncpg
import pytest
from stocksense_data_access.postgres import PostgresPool
from stocksense_tenancy import TENANT_TABLES, with_tenant

T = TypeVar("T")
SCHEMAS = ("app", "ledger", "market", "docs", "trading", "tenant", "platform")


from tests.integration.conftest import (  # noqa: E402
    TENANT_A,
    TENANT_B,
    _admin,
    _ctx,
    _with_pool,
    run,
)


async def _tables(conn: asyncpg.Connection) -> list[asyncpg.Record]:
    return await conn.fetch(
        """
        SELECT n.nspname AS schema, c.relname AS name, c.oid AS oid,
               c.relrowsecurity AS rls, c.relforcerowsecurity AS forced,
               obj_description(c.oid, 'pg_class') AS comment
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p') AND NOT c.relispartition AND n.nspname = ANY($1)
        ORDER BY 1, 2
        """,
        list(SCHEMAS),
    )


def _class_of(row: asyncpg.Record) -> str | None:
    comment = row["comment"] or ""
    return comment.removeprefix("class: ") if comment.startswith("class: ") else None


def test_every_table_has_a_class_comment(scratch_dsn: str) -> None:
    rows = run(_admin(scratch_dsn, _tables))
    assert rows, "no tables found"
    missing = [f"{r['schema']}.{r['name']}" for r in rows if _class_of(r) not in {"S", "T", "P"}]
    assert not missing, f"tables without a 'class: S|T|P' comment: {missing}"


def test_class_t_tables_have_tenant_id_forced_rls_and_a_complete_policy(scratch_dsn: str) -> None:
    async def check(conn: asyncpg.Connection) -> list[str]:
        problems: list[str] = []
        for r in await _tables(conn):
            if _class_of(r) != "T":
                continue
            name = f"{r['schema']}.{r['name']}"
            col = await conn.fetchrow(
                "SELECT data_type, is_nullable FROM information_schema.columns "
                "WHERE table_schema=$1 AND table_name=$2 AND column_name='tenant_id'",
                r["schema"],
                r["name"],
            )
            if col is None or col["data_type"] != "uuid" or col["is_nullable"] != "NO":
                problems.append(f"{name}: tenant_id must be a NOT NULL uuid")
            if not (r["rls"] and r["forced"]):
                problems.append(f"{name}: RLS must be enabled and forced")
            policies = await conn.fetch(
                "SELECT policyname, cmd, qual, with_check FROM pg_policies "
                "WHERE schemaname=$1 AND tablename=$2",
                r["schema"],
                r["name"],
            )
            if not [p for p in policies if p["policyname"] == "tenant_isolation"]:
                problems.append(f"{name}: no tenant_isolation policy")
            for p in policies:
                if p["policyname"] == "tenant_isolation":
                    for part in (p["qual"], p["with_check"]):
                        if not part or "app.tenant_id" not in part:
                            problems.append(f"{name}: tenant_isolation needs USING and WITH CHECK")
                        elif "true" in part:  # missing_ok would swallow an unset tenant
                            problems.append(f"{name}: tenant_isolation must not use missing_ok")
                elif name == "tenant.members" and p["policyname"] == "user_membership":
                    # the one allowed extra: read-only, and only the caller's own memberships
                    if p["cmd"] != "SELECT" or "app.user_id" not in (p["qual"] or ""):
                        problems.append(f"{name}: user_membership must be a SELECT on app.user_id")
                else:
                    problems.append(f"{name}: unexpected policy {p['policyname']}")
        return problems

    assert run(_admin(scratch_dsn, check)) == []


def test_class_s_tables_never_have_tenant_id(scratch_dsn: str) -> None:
    async def check(conn: asyncpg.Connection) -> list[str]:
        bad = []
        for r in await _tables(conn):
            if _class_of(r) != "S":
                continue
            has = await conn.fetchval(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_schema=$1 AND table_name=$2 AND column_name='tenant_id'",
                r["schema"],
                r["name"],
            )
            if has:
                bad.append(f"{r['schema']}.{r['name']}")
        return bad

    assert run(_admin(scratch_dsn, check)) == []


def test_registry_matches_the_class_t_tables_in_app_ledger_and_trading(scratch_dsn: str) -> None:
    rows = run(_admin(scratch_dsn, _tables))
    actual = {
        f"{r['schema']}.{r['name']}"
        for r in rows
        if _class_of(r) == "T" and r["schema"] in {"app", "ledger", "trading"}
    }
    assert actual == set(TENANT_TABLES)


def test_every_index_on_a_class_t_table_leads_with_tenant_id(scratch_dsn: str) -> None:
    async def check(conn: asyncpg.Connection) -> list[str]:
        bad = []
        for r in await _tables(conn):
            if _class_of(r) != "T":
                continue
            idx = await conn.fetch(
                """
                SELECT i.indexrelid::regclass::text AS name,
                       (SELECT attname FROM pg_attribute
                        WHERE attrelid = i.indrelid AND attnum = i.indkey[0]) AS first_col
                FROM pg_index i WHERE i.indrelid = $1
                """,
                r["oid"],
            )
            bad += [
                f"{x['name']} leads with {x['first_col']}"
                for x in idx
                if x["first_col"] != "tenant_id"
            ]
        return bad

    assert run(_admin(scratch_dsn, check)) == []


def test_the_app_role_cannot_bypass_rls_or_own_tables(scratch_dsn: str) -> None:
    async def check(conn: asyncpg.Connection) -> None:
        for role in ("stocksense_app", "stocksense_shared", "stocksense_admin_ro"):
            r = await conn.fetchrow(
                "SELECT rolsuper, rolbypassrls, rolcanlogin FROM pg_roles WHERE rolname=$1", role
            )
            assert r is not None and not r["rolsuper"] and not r["rolbypassrls"], role
        owned = await conn.fetch(
            "SELECT c.relname FROM pg_class c JOIN pg_roles o ON o.oid=c.relowner "
            "WHERE o.rolname='stocksense_app'"
        )
        assert owned == []

    run(_admin(scratch_dsn, check))


# ------------------------------------------------------------------------------ behaviour


def test_a_tenant_sees_only_its_own_rows_and_cannot_touch_anothers(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        async with with_tenant(pool, _ctx(TENANT_A)) as conn:
            await conn.execute(
                "INSERT INTO trading.positions (symbol, quantity, average_cost, realised_pnl) "
                "VALUES ('ISOL1', 10, 100.0, 0)"
            )
        async with with_tenant(pool, _ctx(TENANT_B)) as conn:
            assert await conn.fetchval("SELECT count(*) FROM trading.positions") == 0
            # the same key is free in another tenant: no collision, no existence leak
            await conn.execute(
                "INSERT INTO trading.positions (symbol, quantity, average_cost, realised_pnl) "
                "VALUES ('ISOL1', 99, 1.0, 0)"
            )
            # B cannot update or delete A's row
            assert await conn.execute("UPDATE trading.positions SET quantity = 0") == "UPDATE 1"
            await conn.execute("DELETE FROM trading.positions")
        async with with_tenant(pool, _ctx(TENANT_A)) as conn:
            row = await conn.fetchrow(
                "SELECT quantity, tenant_id FROM trading.positions WHERE symbol = 'ISOL1'"
            )
            assert row is not None and row["quantity"] == 10 and row["tenant_id"] == TENANT_A

    _with_pool(tenants, go)


def test_a_write_naming_another_tenant_is_rejected(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        async with with_tenant(pool, _ctx(TENANT_B)) as conn:
            with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                await conn.execute(
                    "INSERT INTO trading.positions (tenant_id, symbol, quantity, average_cost, "
                    "realised_pnl) VALUES ($1, 'TCS', 1, 1.0, 0)",
                    TENANT_A,
                )

    _with_pool(tenants, go)


def test_an_unset_context_raises_on_every_class_t_table(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        for table in TENANT_TABLES:
            async with pool.connection() as conn:
                with pytest.raises(asyncpg.exceptions.UndefinedObjectError):
                    await conn.fetchval(f"SELECT count(*) FROM {table}")

    _with_pool(tenants, go)


def test_the_tenant_setting_does_not_leak_to_the_next_user_of_the_connection(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        async with with_tenant(pool, _ctx(TENANT_A)) as conn:
            assert await conn.fetchval("SELECT count(*) FROM trading.positions") >= 1
        # same pool, same (only) connection: the setting must be gone after commit
        async with pool.connection() as conn:
            # PostgreSQL leaves the setting as an empty string on this connection after commit,
            # so the read fails on ''::uuid. Either error means access is closed, never open.
            with pytest.raises(
                (
                    asyncpg.exceptions.UndefinedObjectError,
                    asyncpg.exceptions.InvalidTextRepresentationError,
                )
            ):
                await conn.fetchval("SELECT count(*) FROM trading.positions")

    _with_pool(tenants, go)


def test_the_app_role_cannot_rewrite_or_delete_the_audit_log(
    tenants: str, scratch_dsn: str
) -> None:
    async def go(pool: PostgresPool) -> None:
        async with with_tenant(pool, _ctx(TENANT_A)) as conn:
            await conn.execute(
                "INSERT INTO platform.audit_log (tenant_id, actor_type, action, hash) "
                "VALUES ($1, 'user', 'test', 'h1')",
                TENANT_A,
            )
        async with with_tenant(pool, _ctx(TENANT_A)) as conn:
            with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                await conn.execute("UPDATE platform.audit_log SET action = 'x'")

    _with_pool(tenants, go)

    async def as_owner(conn: asyncpg.Connection) -> None:
        with pytest.raises(asyncpg.exceptions.RaiseError):  # trigger stops even a superuser
            await conn.execute("DELETE FROM platform.audit_log")

    run(_admin(scratch_dsn, as_owner))


def test_migrations_are_idempotent_on_rerun(scratch_dsn: str) -> None:
    from tests.integration.conftest import _load_run_migrations  # type: ignore[import-not-found]

    assert run(_load_run_migrations().run_migrations(scratch_dsn)) == []
