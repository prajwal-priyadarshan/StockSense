"""Integration fixtures: a throwaway, fully migrated Postgres database.

Needs a reachable Postgres with TimescaleDB and pgvector (the compose `postgres` service). Set
TEST_POSTGRES_ADMIN_DSN to a superuser DSN on the `postgres` database; the default matches the
compose file. Tests are skipped when it cannot be reached. A scratch database is created and
dropped per session, so the development database is never touched.
"""

from __future__ import annotations

import asyncio
import importlib.machinery
import importlib.util
import os
import uuid
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import TypeVar

import asyncpg
import pytest
from stocksense_data_access.postgres import PostgresPool
from stocksense_tenancy import Role, TenantContext

ADMIN_DSN = os.environ.get(
    "TEST_POSTGRES_ADMIN_DSN", "postgresql://stocksense:stocksense@localhost:5432/postgres"
)
BACKEND = Path(__file__).resolve().parents[2]


def _load_run_migrations():  # noqa: ANN202
    path = BACKEND / "scripts" / "run_migrations"
    loader = importlib.machinery.SourceFileLoader("run_migrations_script", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _with_db(dsn: str, name: str) -> str:
    head, _, _ = dsn.rpartition("/")
    return f"{head}/{name}"


T = TypeVar("T")
TENANT_A = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
TENANT_B = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
USER = uuid.UUID("00000000-0000-0000-0000-000000000001")  # seeded by migration 0011
LOGIN_ROLE = "tt_app_login"
LOGIN_PASSWORD = "tt_app_login_pw"


def run(coro: Awaitable[T]) -> T:
    return asyncio.run(coro)  # type: ignore[arg-type]


async def _admin(dsn: str, fn: Callable[[asyncpg.Connection], Awaitable[T]]) -> T:
    conn = await asyncpg.connect(dsn)
    try:
        return await fn(conn)
    finally:
        await conn.close()


def _login_dsn(admin_dsn: str) -> str:
    head, _, db = admin_dsn.rpartition("/")
    host = head.split("@", 1)[1]
    return f"postgresql://{LOGIN_ROLE}:{LOGIN_PASSWORD}@{host}/{db}"


@pytest.fixture(scope="session")
def tenants(scratch_dsn: str) -> str:
    """Two tenants and a restricted login role. Returns the DSN of that login."""

    async def setup(conn: asyncpg.Connection) -> None:
        for tid, name in ((TENANT_A, "A"), (TENANT_B, "B")):
            await conn.execute(
                "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, $2, 'free') "
                "ON CONFLICT DO NOTHING",
                tid,
                name,
            )
        await conn.execute(f"DROP ROLE IF EXISTS {LOGIN_ROLE}")
        await conn.execute(
            f"CREATE ROLE {LOGIN_ROLE} LOGIN PASSWORD '{LOGIN_PASSWORD}' IN ROLE stocksense_app"
        )

    run(_admin(scratch_dsn, setup))
    return _login_dsn(scratch_dsn)


def _ctx(tenant: uuid.UUID) -> TenantContext:
    return TenantContext(tenant_id=tenant, user_id=USER, role=Role.OWNER)


def _with_pool(dsn: str, fn: Callable[[PostgresPool], Awaitable[T]]) -> T:
    async def go() -> T:
        pool = PostgresPool(dsn, min_size=1, max_size=2)
        await pool.open()
        try:
            return await fn(pool)
        finally:
            await pool.close()

    return run(go())


@pytest.fixture(scope="session")
def scratch_dsn() -> Iterator[str]:
    name = f"stocksense_test_{uuid.uuid4().hex[:10]}"

    async def create() -> None:
        conn = await asyncpg.connect(ADMIN_DSN, timeout=3)
        try:
            await conn.execute(f'CREATE DATABASE "{name}"')
        finally:
            await conn.close()

    try:
        asyncio.run(create())
    except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
        pytest.skip(f"no Postgres available for integration tests: {exc}")

    dsn = _with_db(ADMIN_DSN, name)
    asyncio.run(_load_run_migrations().run_migrations(dsn))
    yield dsn

    async def drop() -> None:
        conn = await asyncpg.connect(ADMIN_DSN)
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        finally:
            await conn.close()

    asyncio.run(drop())


API_PW = "api-password-1234"
WORKER_PW = "worker-password-1234"
TENANTSVC_PW = "tenantsvc-password-1234"
SCHEMAS = ("app", "ledger", "market", "docs", "trading", "tenant", "platform")


def _roles_script():  # noqa: ANN202
    path = BACKEND / "scripts" / "create_login_roles"
    loader = importlib.machinery.SourceFileLoader("create_login_roles_script", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _dsn(admin_dsn: str, role: str, password: str) -> str:
    head, _, db = admin_dsn.rpartition("/")
    return f"postgresql://{role}:{password}@{head.split('@', 1)[1]}/{db}"


@pytest.fixture(scope="session")
def logins(scratch_dsn: str) -> dict[str, str]:
    script = _roles_script()
    names = run(
        script.create_login_roles(
            scratch_dsn,
            {
                "stocksense_api": API_PW,
                "stocksense_worker": WORKER_PW,
                "stocksense_tenantsvc": TENANTSVC_PW,
            },
        )
    )
    assert names == ["stocksense_api", "stocksense_worker", "stocksense_tenantsvc"]

    # tenants must exist (platform rows), as in the isolation tests
    async def seed(conn: asyncpg.Connection) -> None:
        for tid, name in ((TENANT_A, "A"), (TENANT_B, "B")):
            await conn.execute(
                "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, $2, 'free') "
                "ON CONFLICT DO NOTHING",
                tid,
                name,
            )

    run(_admin(scratch_dsn, seed))
    return {
        "api": _dsn(scratch_dsn, "stocksense_api", API_PW),
        "worker": _dsn(scratch_dsn, "stocksense_worker", WORKER_PW),
        "tenantsvc": _dsn(scratch_dsn, "stocksense_tenantsvc", TENANTSVC_PW),
    }
