"""Every class T repository, against real row-level security, as the restricted login role and
for two tenants (REMAINING-WORK A-25, A-63). Fakes cannot show that a policy, a composite key or
an ON CONFLICT target is right; this can."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from stocksense_data_access import (
    AlertsRepository,
    AnalysisReportsRepository,
    ConversationsRepository,
    PostgresPool,
    TradingRepository,
    WatchlistRepository,
)
from stocksense_data_access.alerts_repo import RuleRow
from stocksense_data_access.conversations_repo import MessageRow

from tests.integration.conftest import TENANT_A, TENANT_B, USER, _ctx, _with_pool

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
A, B = _ctx(TENANT_A), _ctx(TENANT_B)


def test_watchlist_is_per_tenant_and_bitemporal(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = WatchlistRepository(pool)
        await repo.set_watchlist(A, USER, ["INFY"], NOW)
        await repo.set_watchlist(A, USER, ["INFY", "TCS"], NOW.replace(hour=11))
        assert await repo.current(A, USER, NOW.replace(hour=10, minute=30)) == ["INFY"]
        assert await repo.current(A, USER, NOW.replace(hour=12)) == ["INFY", "TCS"]
        assert await repo.current(B, USER, NOW.replace(hour=12)) == []  # B sees nothing of A

    _with_pool(tenants, go)


def test_alert_rules_state_and_alerts_are_per_tenant_with_the_same_ids(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = AlertsRepository(pool)
        rule = RuleRow("r1", "belief.derate.5 > 0.40", "warning", 3600)
        await repo.save_rule(A, rule)
        await repo.save_rule(B, RuleRow("r1", "belief.rerate.5 > 0.50", "info", 60))  # same id
        assert [r.expression for r in await repo.enabled_rules(A)] == ["belief.derate.5 > 0.40"]
        assert [r.expression for r in await repo.enabled_rules(B)] == ["belief.rerate.5 > 0.50"]

        await repo.save_state(A, "r1", "INFY", True, NOW)
        await repo.save_state(A, "r1", "INFY", False, NOW)  # upsert on the composite key
        assert (await repo.states(A))[("r1", "INFY")].active is False
        assert await repo.states(B) == {}

        fired = dict(
            alert_id="a1", rule_id="r1", subject="INFY", severity="warning", value=0.5,
            fired_at=NOW, causes=["belief:1"],
        )  # fmt: skip
        assert await repo.insert_alert(A, **fired) is True
        assert await repo.insert_alert(A, **fired) is False  # idempotent
        assert await repo.insert_alert(B, **fired) is True  # same alert id is free in tenant B
        assert len(await repo.recent_alerts(A)) == 1 and len(await repo.recent_alerts(B)) == 1

    _with_pool(tenants, go)


def test_conversations_messages_and_reports_are_isolated(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        chats = ConversationsRepository(pool)
        sid = await chats.create_session(A, USER)
        await chats.append(A, sid, MessageRow(role="user", content="hello"))
        await chats.append(A, sid, MessageRow(role="assistant", content="hi", facts=["f1"]))
        assert [m["seq"] for m in await chats.history(A, sid)] == [1, 2]
        assert await chats.session_exists(A, sid, USER) is True
        # B cannot see, probe or read A's session: the probe is indistinguishable from "missing"
        assert await chats.session_exists(B, sid, USER) is False
        assert await chats.history(B, sid) == []

        reports = AnalysisReportsRepository(pool)
        common = dict(
            workflow_id="wf-1", symbol="INFY", horizon=5, snapshot_date=NOW.date(),
            stages=["gather"], narrative="n", answer_source="template", reasons=[], facts=[],
        )  # fmt: skip
        await reports.save(A, **common)
        await reports.save(B, **{**common, "narrative": "B's own"})  # same workflow id
        a, b = await reports.get(A, "wf-1"), await reports.get(B, "wf-1")
        assert a is not None and a["narrative"] == "n"
        assert b is not None and b["narrative"] == "B's own"

    _with_pool(tenants, go)


def _proposal(pid: str) -> dict[str, object]:
    return dict(
        proposal_id=pid, proposal_key="INFY|buy|5", symbol="INFY", side="buy", horizon=5,
        quantity=10, limit_price=100.0, notional=1000.0, state="proposed",
        policy_version="policy-v1", rationale={"why": "test"}, created_known_time=NOW,
        expires_at=NOW.replace(hour=15),
    )  # fmt: skip


def test_trading_flow_is_isolated_and_keys_are_per_tenant(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = TradingRepository(pool)
        # the same ids and the same live proposal key in two tenants must not collide
        assert await repo.insert_proposal(A, _proposal("p1")) is True
        assert await repo.insert_proposal(A, _proposal("p2")) is False  # one live per key, in A
        assert await repo.insert_proposal(B, _proposal("p1")) is True
        assert (await repo.get_proposal(A, "p1")) is not None
        assert await repo.get_proposal(B, "p2") is None

        order = dict(
            client_order_id="o1", proposal_id="p1", symbol="INFY", side="buy", quantity=10,
            limit_price=100.0, state="approved",
        )  # fmt: skip
        await repo.insert_order(A, order)
        await repo.insert_order(B, order)
        await repo.record_order_change(
            A, "o1",
            transitions=[("approved", "submit", "submitted"), ("submitted", "fill", "filled")],
            state="filled", filled_quantity=10, average_price=100.0,
            fills=[("f1", 10, 100.0, 5.0)], known_time=NOW,
        )  # fmt: skip
        assert (await repo.get_order(A, "o1"))["state"] == "filled"  # type: ignore[index]
        assert (await repo.get_order(B, "o1"))["state"] == "approved"  # type: ignore[index]
        assert len(await repo.transitions_of(A, "o1")) == 2
        assert await repo.transitions_of(B, "o1") == []
        assert [f["fill_id"] for f in await repo.fills_with_sides(A)] == ["f1"]
        assert await repo.fills_with_sides(B) == []

        await repo.save_position(A, "INFY", 10, 100.0, 0.0, NOW)
        await repo.save_position(A, "INFY", 20, 100.0, 0.0, NOW)  # upsert
        assert [p["quantity"] for p in await repo.positions(A)] == [20]
        assert await repo.positions(B) == []

        await repo.record_reconciliation(A, "run-1", NOW, [])
        await repo.record_reconciliation(A, "run-1", NOW, [{"kind": "position"}])  # idempotent
        await repo.record_reconciliation(B, "run-1", NOW, [{"kind": "position"}])  # per tenant

    _with_pool(tenants, go)


def test_killswitch_is_per_tenant_and_works_for_a_brand_new_tenant(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = TradingRepository(pool)
        fresh = _ctx(uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc"))
        # a tenant created after the migration has no killswitch row; setting must create it
        await _ensure_tenant(pool, fresh.tenant_id)
        assert (await repo.killswitch(fresh))["active"] is False
        await repo.set_killswitch(fresh, active=True, reason="test", by="owner", at=NOW)
        assert (await repo.killswitch(fresh))["active"] is True
        assert (await repo.killswitch(A))["active"] is False  # other tenants unaffected

    _with_pool(tenants, go)


async def _ensure_tenant(pool: PostgresPool, tenant_id: uuid.UUID) -> None:
    # tenants are platform rows; the app role may only read them, so create via the admin DSN
    import asyncpg

    from tests.integration.conftest import ADMIN_DSN, _with_db

    dsn = pool._dsn  # noqa: SLF001 - test helper reuses the login DSN's database
    db = dsn.rsplit("/", 1)[1]
    admin = await asyncpg.connect(_with_db(ADMIN_DSN, db))
    try:
        await admin.execute(
            "INSERT INTO platform.tenants (tenant_id, name, plan_id) VALUES ($1, 'fresh', 'free') "
            "ON CONFLICT DO NOTHING",
            tenant_id,
        )
    finally:
        await admin.close()


def test_rule_crud_is_per_tenant_and_deleting_keeps_past_alerts(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = AlertsRepository(pool)
        rule = RuleRow("crud-rule", "belief.derate.5 > 0.40", "warning", 3600)
        await repo.save_rule(A, rule)
        assert [r["rule_id"] for r in await repo.list_rules(A) if r["rule_id"] == "crud-rule"]
        assert not [r for r in await repo.list_rules(B) if r["rule_id"] == "crud-rule"]

        assert await repo.set_rule_enabled(A, "crud-rule", False) is True
        assert await repo.set_rule_enabled(B, "crud-rule", False) is False  # B cannot touch A's
        assert "crud-rule" not in [r.rule_id for r in await repo.enabled_rules(A)]

        assert await repo.delete_rule(B, "crud-rule") is False
        assert await repo.delete_rule(A, "crud-rule") is True
        assert await repo.delete_rule(A, "crud-rule") is False  # already gone
        assert "crud-rule" not in [r["rule_id"] for r in await repo.list_rules(A)]

        await repo.save_rule(A, rule)  # the same id comes back enabled
        assert "crud-rule" in [r.rule_id for r in await repo.enabled_rules(A)]
        assert await repo.acknowledge_alert(A, "no-such-alert") is False

    _with_pool(tenants, go)


def test_trading_policy_is_per_tenant_versioned_and_off_without_a_row(tenants: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = TradingRepository(pool)
        assert await repo.get_policy(B) is None  # no row means trading is off
        v1 = await repo.save_policy(
            A, trading_enabled=True, limits={"max_position_value": 50_000},
            acknowledged_at=NOW, updated_by=USER, at=NOW,
        )  # fmt: skip
        v2 = await repo.save_policy(
            A, trading_enabled=False, limits={}, acknowledged_at=None, updated_by=USER, at=NOW
        )
        assert (v1, v2) == (1, 2)
        mine = await repo.get_policy(A)
        assert mine is not None and mine["trading_enabled"] is False and mine["version"] == 2
        assert mine["disclosure_acknowledged_at"] is not None  # an earlier acknowledgement stays
        assert await repo.get_policy(B) is None  # A's change never reaches B

    _with_pool(tenants, go)


def test_the_cross_tenant_watchlist_function_returns_only_active_workspaces_symbols(
    tenants: str, scratch_dsn: str
) -> None:
    import asyncio

    import asyncpg
    from stocksense_data_access import WatchlistRepository as Repo

    async def go() -> None:
        admin = await asyncpg.connect(scratch_dsn)
        try:
            pool = PostgresPool(scratch_dsn)
            await pool.open()
            try:
                repo = WatchlistRepository(pool)
                await repo.set_watchlist(A, USER, ["INFY", "TCS"], NOW.replace(hour=13))
                await repo.set_watchlist(B, USER, ["TCS", "SBIN"], NOW.replace(hour=13))
                got = await Repo(pool).active_symbols_by_tenant(NOW.replace(hour=14))
                assert got[TENANT_A] == {"INFY", "TCS"} and got[TENANT_B] == {"TCS", "SBIN"}

                await admin.execute(
                    "UPDATE platform.tenants SET status = 'suspended' WHERE tenant_id = $1",
                    TENANT_B,
                )
                again = await Repo(pool).active_symbols_by_tenant(NOW.replace(hour=14))
                assert (
                    TENANT_B not in again and TENANT_A in again
                )  # a suspended workspace drops out
                await admin.execute(
                    "UPDATE platform.tenants SET status = 'active' WHERE tenant_id = $1", TENANT_B
                )
            finally:
                await pool.close()
        finally:
            await admin.close()

    asyncio.run(go())
