"""Sentinel rules, per-subject state and fired alerts (PHASE-06 §6.3)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class RuleRow:
    rule_id: str
    expression: str
    severity: str
    cooldown_seconds: int


@dataclass(frozen=True)
class StateRow:
    rule_id: str
    subject: str
    active: bool
    last_fired: datetime | None


class AlertsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save_rule(self, rule: RuleRow) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO app.alert_rules (rule_id, expression, severity, cooldown_seconds) "
                "VALUES ($1, $2, $3, $4) ON CONFLICT (rule_id) DO UPDATE SET expression = "
                "EXCLUDED.expression, severity = EXCLUDED.severity, cooldown_seconds = "
                "EXCLUDED.cooldown_seconds",
                rule.rule_id,
                rule.expression,
                rule.severity,
                rule.cooldown_seconds,
            )

    async def enabled_rules(self) -> list[RuleRow]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT rule_id, expression, severity, cooldown_seconds FROM app.alert_rules "
                "WHERE enabled ORDER BY rule_id"
            )
        return [RuleRow(**dict(row)) for row in rows]

    async def states(self) -> dict[tuple[str, str], StateRow]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT rule_id, subject, active, last_fired FROM ledger.sentinel_state"
            )
        return {(r["rule_id"], r["subject"]): StateRow(**dict(r)) for r in rows}

    async def save_state(
        self, rule_id: str, subject: str, active: bool, last_fired: datetime | None
    ) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ledger.sentinel_state (rule_id, subject, active, last_fired) "
                "VALUES ($1, $2, $3, $4) ON CONFLICT (rule_id, subject) DO UPDATE SET active = "
                "EXCLUDED.active, last_fired = EXCLUDED.last_fired",
                rule_id,
                subject,
                active,
                last_fired,
            )

    async def insert_alert(
        self,
        *,
        alert_id: str,
        rule_id: str,
        subject: str,
        severity: str,
        value: float,
        fired_at: datetime,
        causes: list[str],
    ) -> bool:
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "INSERT INTO ledger.alerts (alert_id, rule_id, subject, severity, value, fired_at, "
                "causes) VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb) ON CONFLICT (alert_id) DO "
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

    async def recent_alerts(self, limit: int = 50) -> list[dict[str, Any]]:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT alert_id, rule_id, subject, severity, value, fired_at, causes, "
                "acknowledged FROM ledger.alerts ORDER BY fired_at DESC LIMIT $1",
                limit,
            )
        return [dict(row) for row in rows]
