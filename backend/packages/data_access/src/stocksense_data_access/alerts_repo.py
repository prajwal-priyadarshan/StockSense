"""Sentinel rules, per-subject state and fired alerts (PHASE-06 §6.3). Class T: every method takes
the `TenantContext` first and runs inside `with_tenant`, so row-level security scopes it."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stocksense_tenancy import TenantContext, with_tenant

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class RuleRow:
    rule_id: str
    expression: str
    severity: str
    cooldown_seconds: int
    scope: str = "universe"


@dataclass(frozen=True)
class StateRow:
    rule_id: str
    subject: str
    active: bool
    last_fired: datetime | None


class AlertsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save_rule(self, ctx: TenantContext, rule: RuleRow) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO app.alert_rules "
                "(rule_id, expression, severity, cooldown_seconds, scope) "
                "VALUES ($1, $2, $3, $4, $5) ON CONFLICT (tenant_id, rule_id) DO UPDATE SET "
                "expression = "
                "EXCLUDED.expression, severity = EXCLUDED.severity, cooldown_seconds = "
                "EXCLUDED.cooldown_seconds, scope = EXCLUDED.scope, deleted_at = NULL, "
                "enabled = TRUE",
                rule.rule_id,
                rule.expression,
                rule.severity,
                rule.cooldown_seconds,
                rule.scope,
            )

    async def enabled_rules(self, ctx: TenantContext) -> list[RuleRow]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT rule_id, expression, severity, cooldown_seconds, scope "
                "FROM app.alert_rules "
                "WHERE enabled AND deleted_at IS NULL ORDER BY rule_id"
            )
        return [RuleRow(**dict(row)) for row in rows]

    async def list_rules(self, ctx: TenantContext) -> list[dict[str, Any]]:
        """Every rule the tenant has that is not deleted, enabled or not."""
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT rule_id, expression, severity, cooldown_seconds, enabled, scope "
                "FROM app.alert_rules WHERE deleted_at IS NULL ORDER BY rule_id"
            )
        return [dict(row) for row in rows]

    async def set_rule_enabled(self, ctx: TenantContext, rule_id: str, enabled: bool) -> bool:
        async with with_tenant(self._pool, ctx) as conn:
            result = await conn.execute(
                "UPDATE app.alert_rules SET enabled = $2 WHERE rule_id = $1 AND deleted_at IS NULL",
                rule_id,
                enabled,
            )
        return bool(result.endswith(" 1"))

    async def delete_rule(self, ctx: TenantContext, rule_id: str) -> bool:
        """Hide a rule and stop it firing. Its past alerts stay."""
        async with with_tenant(self._pool, ctx) as conn:
            result = await conn.execute(
                "UPDATE app.alert_rules SET deleted_at = now(), enabled = FALSE "
                "WHERE rule_id = $1 AND deleted_at IS NULL",
                rule_id,
            )
        return bool(result.endswith(" 1"))

    async def acknowledge_alert(self, ctx: TenantContext, alert_id: str) -> bool:
        async with with_tenant(self._pool, ctx) as conn:
            result = await conn.execute(
                "UPDATE ledger.alerts SET acknowledged = TRUE WHERE alert_id = $1", alert_id
            )
        return bool(result.endswith(" 1"))

    async def states(self, ctx: TenantContext) -> dict[tuple[str, str], StateRow]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT rule_id, subject, active, last_fired FROM ledger.sentinel_state"
            )
        return {(r["rule_id"], r["subject"]): StateRow(**dict(r)) for r in rows}

    async def save_state(
        self,
        ctx: TenantContext,
        rule_id: str,
        subject: str,
        active: bool,
        last_fired: datetime | None,
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO ledger.sentinel_state (rule_id, subject, active, last_fired) "
                "VALUES ($1, $2, $3, $4) ON CONFLICT (tenant_id, rule_id, subject) DO UPDATE "
                "SET active = "
                "EXCLUDED.active, last_fired = EXCLUDED.last_fired",
                rule_id,
                subject,
                active,
                last_fired,
            )

    async def insert_alert(
        self,
        ctx: TenantContext,
        *,
        alert_id: str,
        rule_id: str,
        subject: str,
        severity: str,
        value: float,
        fired_at: datetime,
        causes: list[str],
    ) -> bool:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "INSERT INTO ledger.alerts (alert_id, rule_id, subject, severity, value, fired_at, "
                "causes) VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb) "
                "ON CONFLICT (tenant_id, alert_id) DO "
                "NOTHING RETURNING alert_id",
                alert_id,
                rule_id,
                subject,
                severity,
                value,
                fired_at,
                json.dumps(causes),
            )
        return row is not None

    async def recent_alerts(self, ctx: TenantContext, limit: int = 50) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT alert_id, rule_id, subject, severity, value, fired_at, causes, "
                "acknowledged FROM ledger.alerts ORDER BY fired_at DESC LIMIT $1",
                limit,
            )
        return [dict(row) for row in rows]
