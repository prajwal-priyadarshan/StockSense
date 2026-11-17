"""The audit log: append-only, hash-chained per tenant (REMAINING-WORK A-49, A-50).

`AuditLog.record` runs inside the caller's transaction, so an action and its audit row commit or
roll back together: there is no state change without a record and no record of a change that did
not happen. Each row's hash covers the previous row's hash, so editing or removing a row breaks the
chain from that point, and `verify_chain` reports where.

Keep `before` and `after` to strings, integers, booleans, nulls, lists and objects. Floats are
avoided because JSONB may re-render them, which would change the hash.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

GENESIS_HASH = "0" * 64
ACTOR_TYPES = ("user", "platform", "system", "support")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def entry_hash(
    prev_hash: str,
    *,
    tenant_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    actor_type: str,
    action: str,
    target: str | None,
    before: Any,
    after: Any,
    request_id: str | None,
    ip: str | None,
    known_time: datetime,
) -> str:
    payload = _canonical(
        [
            prev_hash,
            str(tenant_id) if tenant_id else None,
            str(actor_id) if actor_id else None,
            actor_type,
            action,
            target,
            before,
            after,
            request_id,
            ip,
            known_time.isoformat(),
        ]
    )
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class ChainBreak:
    audit_id: int
    reason: str


class AuditLog:
    async def record(
        self,
        conn: Any,
        *,
        tenant_id: uuid.UUID | None,
        actor_type: str,
        action: str,
        at: datetime,
        actor_id: uuid.UUID | None = None,
        target: str | None = None,
        before: Any = None,
        after: Any = None,
        request_id: str | None = None,
        ip: str | None = None,
    ) -> str:
        """Append one entry and return its hash. `conn` must be inside a transaction."""
        if actor_type not in ACTOR_TYPES:
            raise ValueError(f"unknown actor type {actor_type!r}")
        # One writer per chain at a time, so two concurrent actions cannot both claim the same
        # predecessor. The lock is released when the surrounding transaction ends.
        await conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext($1))", f"audit:{tenant_id or 'platform'}"
        )
        prev = await conn.fetchval(
            "SELECT hash FROM platform.audit_log WHERE tenant_id IS NOT DISTINCT FROM $1 "
            "ORDER BY audit_id DESC LIMIT 1",
            tenant_id,
        )
        prev_hash = prev if prev is not None else GENESIS_HASH
        digest = entry_hash(
            prev_hash,
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            target=target,
            before=before,
            after=after,
            request_id=request_id,
            ip=ip,
            known_time=at,
        )
        await conn.execute(
            "INSERT INTO platform.audit_log (tenant_id, actor_id, actor_type, action, target, "
            "before, after, request_id, ip, known_time, prev_hash, hash) "
            "VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7::jsonb, $8, $9, $10, $11, $12)",
            tenant_id,
            actor_id,
            actor_type,
            action,
            target,
            json.dumps(before) if before is not None else None,
            json.dumps(after) if after is not None else None,
            request_id,
            ip,
            at,
            prev_hash,
            digest,
        )
        return digest

    async def verify_chain(self, conn: Any, tenant_id: uuid.UUID | None) -> list[ChainBreak]:
        """Recompute the whole chain. Empty list means intact."""
        rows = await conn.fetch(
            "SELECT audit_id, tenant_id, actor_id, actor_type, action, target, before, after, "
            "request_id, ip, known_time, prev_hash, hash FROM platform.audit_log "
            "WHERE tenant_id IS NOT DISTINCT FROM $1 ORDER BY audit_id",
            tenant_id,
        )
        breaks: list[ChainBreak] = []
        expected_prev = GENESIS_HASH
        for row in rows:
            if row["prev_hash"] != expected_prev:
                breaks.append(ChainBreak(row["audit_id"], "previous hash does not match"))
            recomputed = entry_hash(
                row["prev_hash"],
                tenant_id=row["tenant_id"],
                actor_id=row["actor_id"],
                actor_type=row["actor_type"],
                action=row["action"],
                target=row["target"],
                before=json.loads(row["before"]) if row["before"] is not None else None,
                after=json.loads(row["after"]) if row["after"] is not None else None,
                request_id=row["request_id"],
                ip=row["ip"],
                known_time=row["known_time"],
            )
            if recomputed != row["hash"]:
                breaks.append(ChainBreak(row["audit_id"], "contents do not match their hash"))
            expected_prev = row["hash"]
        return breaks
