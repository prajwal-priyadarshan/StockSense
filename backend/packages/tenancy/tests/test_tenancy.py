import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest
from stocksense_tenancy import TENANT_TABLES, Role, TenantContext, tenant_key, with_tenant

TENANT = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER = uuid.UUID("22222222-2222-2222-2222-222222222222")


def _ctx(role: Role = Role.OWNER) -> TenantContext:
    return TenantContext(tenant_id=TENANT, user_id=USER, role=role)


def test_context_is_immutable_and_validates_ids() -> None:
    ctx = _ctx()
    with pytest.raises(AttributeError):
        ctx.tenant_id = uuid.uuid4()  # type: ignore[misc]
    with pytest.raises(TypeError):
        TenantContext(tenant_id="not-a-uuid", user_id=USER, role=Role.OWNER)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        TenantContext(tenant_id=uuid.UUID(int=0), user_id=USER, role=Role.OWNER)


def test_quotas_are_read_only_copies() -> None:
    source = {"chat_turns_per_day": 20}
    ctx = TenantContext(tenant_id=TENANT, user_id=USER, role=Role.MEMBER, quotas=source)
    source["chat_turns_per_day"] = 10_000
    assert ctx.quotas["chat_turns_per_day"] == 20
    with pytest.raises(TypeError):
        ctx.quotas["x"] = 1  # type: ignore[index]


def test_role_permissions() -> None:
    assert _ctx(Role.OWNER).can_trade() and _ctx(Role.TRADER).can_trade()
    assert not _ctx(Role.MEMBER).can_trade() and not _ctx(Role.VIEWER).can_trade()
    assert _ctx(Role.MEMBER).can_write() and not _ctx(Role.VIEWER).can_write()
    assert not _ctx(Role.PLATFORM_SUPPORT).can_write()


def test_tenant_key_has_the_required_prefix() -> None:
    assert tenant_key(_ctx(), "alerts") == f"t:{TENANT}:alerts"
    assert tenant_key(_ctx(), "quota", "chat", "2026-11-16") == f"t:{TENANT}:quota:chat:2026-11-16"


@pytest.mark.parametrize("bad", ["", "a:b", "a*", "has space"])
def test_tenant_key_rejects_components_that_could_forge_a_namespace(bad: str) -> None:
    with pytest.raises(ValueError):
        tenant_key(_ctx(), "alerts", bad)
    with pytest.raises(ValueError):
        tenant_key(_ctx(), bad)


def test_with_tenant_sets_the_setting_inside_the_transaction() -> None:
    log: list[str] = []

    class Conn:
        async def execute(self, query: str, *params: object) -> None:
            log.append(f"{query} {params}")

    class Pool:
        @asynccontextmanager
        async def transaction(self):  # noqa: ANN201
            log.append("begin")
            yield Conn()
            log.append("commit")

    async def run() -> None:
        async with with_tenant(Pool(), _ctx()) as conn:
            await conn.execute("SELECT 1")

    asyncio.run(run())
    assert log[0] == "begin"
    assert "set_config('app.tenant_id', $1, true)" in log[1]
    assert str(TENANT) in log[1]  # set before any caller query, scoped to the transaction (true)
    assert log[2].startswith("SELECT 1") and log[3] == "commit"


def test_registry_has_no_duplicates_and_only_tenant_schemas() -> None:
    assert len(set(TENANT_TABLES)) == len(TENANT_TABLES)
    assert all(t.split(".")[0] in {"app", "ledger", "trading"} for t in TENANT_TABLES)


def test_a_system_context_carries_exactly_one_tenant() -> None:
    ctx = TenantContext.for_system(TENANT)
    assert ctx.tenant_id == TENANT and ctx.role is Role.SYSTEM
    assert ctx.can_trade() and ctx.can_write()


def test_object_keys_live_under_the_tenant_prefix_and_reject_traversal() -> None:
    from stocksense_tenancy import tenant_object_key, tenant_prefix

    assert tenant_object_key(TENANT, "exports", "a.zip") == f"tenants/{TENANT}/exports/a.zip"
    assert tenant_object_key(TENANT, "x").startswith(tenant_prefix(TENANT))
    for bad in ("", "..", "a/b", "/abs", "a..b", ".hidden", "x" * 200, "with space"):
        with pytest.raises(ValueError):
            tenant_object_key(TENANT, "exports", bad)
    with pytest.raises(ValueError):
        tenant_object_key(TENANT)
