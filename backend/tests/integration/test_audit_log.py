"""The audit log against real Postgres, as the real tenant-service login (REMAINING-WORK A-49,
A-50): hash-chained per tenant, written in the caller's transaction, tamper-evident."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest
from stocksense_data_access import PostgresPool
from stocksense_tenancy import Role, TenantContext, with_tenant
from stocksense_tenant import AuditLog

from tests.integration.conftest import TENANT_A, TENANT_B, _admin, run

NOW = datetime(2026, 11, 17, 9, 0, tzinfo=UTC)
AUDIT = AuditLog()


def _ctx(tenant: uuid.UUID) -> TenantContext:
    return TenantContext(tenant_id=tenant, user_id=uuid.uuid4(), role=Role.SYSTEM)


async def _pool(logins: dict[str, str]) -> PostgresPool:
    pool = PostgresPool(logins["tenantsvc"], min_size=1, max_size=4)
    await pool.open()
    return pool


async def _seed(scratch_dsn: str) -> None:
    async def seed(conn: asyncpg.Connection) -> None:
        for tid, name in ((TENANT_A, "A"), (TENANT_B, "B")):
            await conn.execute(
                "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, $2, 'free') "
                "ON CONFLICT DO NOTHING",
                tid,
                name,
            )

    await _admin(scratch_dsn, seed)


def test_entries_chain_and_verify_per_tenant(scratch_dsn: str, logins: dict[str, str]) -> None:
    async def go() -> None:
        await _seed(scratch_dsn)
        pool = await _pool(logins)
        try:
            hashes = []
            for i, action in enumerate(["register", "member.add", "broker.connect"]):
                async with with_tenant(pool, _ctx(TENANT_A)) as conn:
                    hashes.append(
                        await AUDIT.record(
                            conn,
                            tenant_id=TENANT_A,
                            actor_type="user",
                            action=action,
                            at=NOW + timedelta(seconds=i),
                            after={"n": i, "ok": True},
                        )
                    )
            assert len(set(hashes)) == 3
            async with with_tenant(pool, _ctx(TENANT_A)) as conn:
                assert await AUDIT.verify_chain(conn, TENANT_A) == []
                rows = await conn.fetch(
                    "SELECT prev_hash, hash FROM platform.audit_log ORDER BY audit_id"
                )
            # each entry points at the one before it, the first at the genesis value
            assert rows[0]["prev_hash"] == "0" * 64
            assert [r["prev_hash"] for r in rows[1:]] == [r["hash"] for r in rows[:-1]]
            # tenant B has its own, independent chain starting from genesis
            async with with_tenant(pool, _ctx(TENANT_B)) as conn:
                first = await AUDIT.record(
                    conn, tenant_id=TENANT_B, actor_type="system", action="x", at=NOW
                )
                assert await conn.fetchval("SELECT prev_hash FROM platform.audit_log") == "0" * 64
                assert first
        finally:
            await pool.close()

    run(go())


def test_the_app_roles_see_only_their_own_tenants_entries(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go() -> None:
        pool = PostgresPool(logins["api"])
        await pool.open()
        try:
            async with with_tenant(pool, _ctx(TENANT_B)) as conn:
                tenants = {
                    r["tenant_id"] for r in await conn.fetch("SELECT * FROM platform.audit_log")
                }
            assert tenants <= {TENANT_B}
            async with with_tenant(pool, _ctx(TENANT_B)) as conn:
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute("DELETE FROM platform.audit_log")
        finally:
            await pool.close()

    run(go())


def test_tampering_is_detected_even_by_a_superuser(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    """The append-only trigger stops UPDATE and DELETE, so a determined attacker has to disable it
    first. Even then the chain exposes the edit, which is the point of hashing."""

    async def go() -> None:
        pool = await _pool(logins)
        victim = uuid.UUID("cccccccc-0000-0000-0000-000000000001")

        async def mk(conn: asyncpg.Connection) -> None:
            await conn.execute(
                "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, 'T', 'free')",
                victim,
            )

        await _admin(scratch_dsn, mk)
        try:
            for i in range(4):
                async with with_tenant(pool, _ctx(victim)) as conn:
                    await AUDIT.record(
                        conn, tenant_id=victim, actor_type="user", action=f"a{i}",
                        at=NOW + timedelta(seconds=i), after={"i": i},
                    )  # fmt: skip

            async def tamper(conn: asyncpg.Connection) -> None:
                with pytest.raises(asyncpg.exceptions.RaiseError):
                    await conn.execute("UPDATE platform.audit_log SET action = 'x'")
                await conn.execute(
                    "ALTER TABLE platform.audit_log DISABLE TRIGGER audit_log_append_only"
                )
                await conn.execute(
                    "UPDATE platform.audit_log SET action = 'edited' WHERE tenant_id = $1 "
                    "AND action = 'a1'",
                    victim,
                )
                await conn.execute(
                    "ALTER TABLE platform.audit_log ENABLE TRIGGER audit_log_append_only"
                )

            await _admin(scratch_dsn, tamper)
            async with with_tenant(pool, _ctx(victim)) as conn:
                breaks = await AUDIT.verify_chain(conn, victim)
            assert [b.reason for b in breaks] == ["contents do not match their hash"]

            async def delete_one(conn: asyncpg.Connection) -> None:
                await conn.execute(
                    "ALTER TABLE platform.audit_log DISABLE TRIGGER audit_log_append_only"
                )
                await conn.execute(
                    "DELETE FROM platform.audit_log WHERE tenant_id = $1 AND action = 'a2'", victim
                )
                await conn.execute(
                    "ALTER TABLE platform.audit_log ENABLE TRIGGER audit_log_append_only"
                )

            await _admin(scratch_dsn, delete_one)
            async with with_tenant(pool, _ctx(victim)) as conn:
                reasons = [b.reason for b in await AUDIT.verify_chain(conn, victim)]
            assert "previous hash does not match" in reasons  # a removed row breaks the link
        finally:
            await pool.close()

    run(go())


def test_the_entry_commits_or_rolls_back_with_the_action(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go() -> None:
        pool = await _pool(logins)
        try:

            class Boom(Exception):
                pass

            with pytest.raises(Boom):
                async with with_tenant(pool, _ctx(TENANT_A)) as conn:
                    await AUDIT.record(
                        conn, tenant_id=TENANT_A, actor_type="user", action="never.happened", at=NOW
                    )
                    raise Boom
            async with with_tenant(pool, _ctx(TENANT_A)) as conn:
                assert (
                    await conn.fetchval(
                        "SELECT count(*) FROM platform.audit_log WHERE action = 'never.happened'"
                    )
                    == 0
                )
        finally:
            await pool.close()

    run(go())


def test_concurrent_writers_cannot_fork_the_chain(scratch_dsn: str, logins: dict[str, str]) -> None:
    async def go() -> None:
        pool = await _pool(logins)
        tenant = uuid.UUID("dddddddd-0000-0000-0000-000000000001")

        async def mk(conn: asyncpg.Connection) -> None:
            await conn.execute(
                "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, 'C', 'free')",
                tenant,
            )

        await _admin(scratch_dsn, mk)
        try:

            async def one(i: int) -> None:
                async with with_tenant(pool, _ctx(tenant)) as conn:
                    await AUDIT.record(
                        conn, tenant_id=tenant, actor_type="system", action=f"c{i}", at=NOW
                    )

            await asyncio.gather(*(one(i) for i in range(12)))
            async with with_tenant(pool, _ctx(tenant)) as conn:
                assert await AUDIT.verify_chain(conn, tenant) == []
                n = await conn.fetchval("SELECT count(*) FROM platform.audit_log")
                tips = await conn.fetchval(
                    "SELECT count(*) FROM platform.audit_log a WHERE NOT EXISTS "
                    "(SELECT 1 FROM platform.audit_log b WHERE b.prev_hash = a.hash)"
                )
            assert n == 12 and tips == 1  # one linear chain, exactly one head
        finally:
            await pool.close()

    run(go())


def test_platform_events_have_their_own_chain_and_only_the_tenant_service_writes_them(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go() -> None:
        svc = await _pool(logins)
        api = PostgresPool(logins["api"])
        await api.open()
        try:
            async with svc.transaction() as conn:
                await AUDIT.record(
                    conn, tenant_id=None, actor_type="platform", action="tenant.suspend", at=NOW
                )
                assert await AUDIT.verify_chain(conn, None) == []
            async with api.transaction() as conn:
                await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(TENANT_A))
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await AUDIT.record(
                        conn, tenant_id=None, actor_type="platform", action="forged", at=NOW
                    )
        finally:
            await svc.close()
            await api.close()

    run(go())


def test_an_unknown_actor_type_is_refused() -> None:
    class Conn:
        async def execute(self, *a: object) -> None: ...

    with pytest.raises(ValueError):
        run(AUDIT.record(Conn(), tenant_id=TENANT_A, actor_type="robot", action="x", at=NOW))
