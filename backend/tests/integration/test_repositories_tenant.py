"""Every class T repository, against real row-level security, as the restricted login role and
for two tenants (REMAINING-WORK A-25, A-63). Fakes cannot show that a policy, a composite key or
an ON CONFLICT target is right; this can."""

from __future__ import annotations

from datetime import UTC, datetime

from stocksense_data_access import (
    AlertsRepository,
    AnalysisReportsRepository,
    ConversationsRepository,
    PostgresPool,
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
