"""Chat sessions and messages (`ledger.conversations`, `ledger.messages`; PHASE-05 §6.9)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from stocksense_tenancy import TenantContext, with_tenant

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class MessageRow:
    role: str
    content: str
    intent: str | None = None
    symbol: str | None = None
    facts: list[str] = field(default_factory=list)
    answer_source: str | None = None
    violations: list[str] = field(default_factory=list)


class ConversationsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def create_session(self, ctx: TenantContext, user_id: uuid.UUID) -> uuid.UUID:
        session_id = uuid.uuid4()
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO ledger.conversations (session_id, user_id) VALUES ($1, $2)",
                session_id,
                user_id,
            )
        return session_id

    async def session_exists(
        self, ctx: TenantContext, session_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT 1 FROM ledger.conversations WHERE session_id = $1 AND user_id = $2",
                session_id,
                user_id,
            )
        return row is not None

    async def append(self, ctx: TenantContext, session_id: uuid.UUID, message: MessageRow) -> None:
        """Append in one transaction so `seq` stays gap-free even under concurrent writers."""
        async with with_tenant(self._pool, ctx) as conn:
            seq = await conn.fetchval(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM ledger.messages WHERE session_id = $1",
                session_id,
            )
            await conn.execute(
                "INSERT INTO ledger.messages (message_id, session_id, seq, role, content, intent, "
                "symbol, facts, answer_source, violations) VALUES ($1, $2, $3, $4, $5, $6, $7, "
                "$8::jsonb, $9, $10::jsonb)",
                uuid.uuid4(),
                session_id,
                seq,
                message.role,
                message.content,
                message.intent,
                message.symbol,
                json.dumps(message.facts),
                message.answer_source,
                json.dumps(message.violations),
            )

    async def history(
        self, ctx: TenantContext, session_id: uuid.UUID, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT seq, role, content, intent, symbol, facts, answer_source, violations "
                "FROM ledger.messages WHERE session_id = $1 ORDER BY seq DESC LIMIT $2",
                session_id,
                limit,
            )
        return [dict(row) for row in reversed(rows)]


class AnalysisReportsRepository:
    """Completed deep-analysis reports (`ledger.analysis_reports`). Writes are upserts keyed by the
    workflow id, so a retried activity cannot create a second report."""

    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save(
        self,
        ctx: TenantContext,
        *,
        workflow_id: str,
        symbol: str,
        horizon: int,
        snapshot_date: date,
        stages: list[str],
        narrative: str | None,
        answer_source: str,
        reasons: list[str],
        facts: list[str],
        agents: list[dict[str, Any]] | None = None,
        challenges: list[dict[str, str]] | None = None,
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO ledger.analysis_reports (workflow_id, symbol, horizon, snapshot_date, "
                "stages, narrative, answer_source, reasons, facts, agents, challenges) "
                "VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7, $8::jsonb, $9::jsonb, "
                "$10::jsonb, $11::jsonb) "
                "ON CONFLICT (tenant_id, workflow_id) DO UPDATE SET "
                "stages = EXCLUDED.stages, narrative = EXCLUDED.narrative, "
                "answer_source = EXCLUDED.answer_source, reasons = EXCLUDED.reasons, "
                "facts = EXCLUDED.facts, agents = EXCLUDED.agents, "
                "challenges = EXCLUDED.challenges, completed_known_time = now()",
                workflow_id,
                symbol,
                horizon,
                snapshot_date,
                json.dumps(stages),
                narrative,
                answer_source,
                json.dumps(reasons),
                json.dumps(facts),
                json.dumps(agents or []),
                json.dumps(challenges or []),
            )

    async def get(self, ctx: TenantContext, workflow_id: str) -> dict[str, Any] | None:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT workflow_id, symbol, horizon, snapshot_date, stages, narrative, "
                "answer_source, reasons, facts, agents, challenges FROM ledger.analysis_reports "
                "WHERE workflow_id = $1",
                workflow_id,
            )
        if row is None:
            return None
        report = dict(row)
        for column in ("stages", "reasons", "facts", "agents", "challenges"):
            if isinstance(report[column], str):  # asyncpg returns jsonb as text
                report[column] = json.loads(report[column])
        return report
