"""Paper-trading persistence (`trading.*`, PHASE-07). Class T: every method except
`market_snapshot` (shared market data) takes the `TenantContext` first and runs inside
`with_tenant`. Writes are idempotent where a retry could
repeat them: proposals and orders are keyed by deterministic ids, and transitions by sequence."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from stocksense_tenancy import TenantContext, with_tenant

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class MarketSnapshot:
    symbol: str
    last_close: float
    previous_close: float
    average_volume_20d: float


class TradingRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    # --- proposals ----------------------------------------------------------------------------

    async def insert_proposal(self, ctx: TenantContext, row: dict[str, Any]) -> bool:
        """False when the id exists or another live proposal already holds this key."""
        async with with_tenant(self._pool, ctx) as conn:
            found = await conn.fetchrow(
                "INSERT INTO trading.proposals (proposal_id, proposal_key, symbol, side, horizon, "
                "quantity, limit_price, notional, state, policy_version, rationale, "
                "created_known_time, expires_at, workflow_id) VALUES ($1, $2, $3, $4, $5, $6, $7, "
                "$8, $9, $10, $11::jsonb, $12, $13, $14) ON CONFLICT DO NOTHING "
                "RETURNING proposal_id",
                row["proposal_id"],
                row["proposal_key"],
                row["symbol"],
                row["side"],
                row["horizon"],
                row["quantity"],
                row["limit_price"],
                row["notional"],
                row["state"],
                row["policy_version"],
                json.dumps(row["rationale"]),
                row["created_known_time"],
                row["expires_at"],
                row.get("workflow_id"),
            )
        return found is not None

    async def get_proposal(self, ctx: TenantContext, proposal_id: str) -> dict[str, Any] | None:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT * FROM trading.proposals WHERE proposal_id = $1", proposal_id
            )
        return _plain(row) if row else None

    async def list_proposals(
        self, ctx: TenantContext, state: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            if state:
                rows = await conn.fetch(
                    "SELECT * FROM trading.proposals WHERE state = $1 ORDER BY created_known_time "
                    "DESC LIMIT $2",
                    state,
                    limit,
                )
            else:
                rows = await conn.fetch(
                    "SELECT * FROM trading.proposals ORDER BY created_known_time DESC LIMIT $1",
                    limit,
                )
        return [_plain(r) for r in rows]

    async def set_proposal_state(
        self,
        ctx: TenantContext,
        proposal_id: str,
        state: str,
        *,
        risk_results: list[dict[str, Any]] | None = None,
        decided_by: str | None = None,
        decided_at: datetime | None = None,
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "UPDATE trading.proposals SET state = $2, "
                "risk_results = COALESCE($3::jsonb, risk_results), "
                "decided_by = COALESCE($4, decided_by), "
                "decided_known_time = COALESCE($5, decided_known_time) WHERE proposal_id = $1",
                proposal_id,
                state,
                json.dumps(risk_results) if risk_results is not None else None,
                decided_by,
                decided_at,
            )

    # --- orders -------------------------------------------------------------------------------

    async def insert_order(self, ctx: TenantContext, order: dict[str, Any]) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO trading.orders (client_order_id, proposal_id, symbol, side, quantity, "
                "limit_price, state) VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT DO NOTHING",
                order["client_order_id"],
                order["proposal_id"],
                order["symbol"],
                order["side"],
                order["quantity"],
                order["limit_price"],
                order["state"],
            )

    async def get_order(self, ctx: TenantContext, client_order_id: str) -> dict[str, Any] | None:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT * FROM trading.orders WHERE client_order_id = $1", client_order_id
            )
        return _plain(row) if row else None

    async def list_orders(self, ctx: TenantContext, limit: int = 50) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT * FROM trading.orders ORDER BY updated_known_time DESC LIMIT $1", limit
            )
        return [_plain(r) for r in rows]

    async def record_order_change(
        self,
        ctx: TenantContext,
        client_order_id: str,
        *,
        transitions: list[tuple[str, str, str]],
        state: str,
        filled_quantity: int,
        average_price: float | None,
        fills: list[tuple[str, int, float, float]],
        known_time: datetime,
    ) -> None:
        """Write the new transitions, the state and the fills in one transaction. Transitions are
        appended by sequence number, so replaying the same change adds nothing new."""
        async with with_tenant(self._pool, ctx) as conn:
            current = await conn.fetchval(
                "SELECT COALESCE(MAX(seq), 0) FROM trading.order_transitions WHERE "
                "client_order_id = $1",
                client_order_id,
            )
            for seq, (from_state, event, to_state) in enumerate(transitions, start=current + 1):
                await conn.execute(
                    "INSERT INTO trading.order_transitions (client_order_id, seq, from_state, "
                    "event, "
                    "to_state, known_time) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING",
                    client_order_id,
                    seq,
                    from_state,
                    event,
                    to_state,
                    known_time,
                )
            await conn.execute(
                "UPDATE trading.orders SET state = $2, filled_quantity = $3, average_price = $4, "
                "updated_known_time = $5 WHERE client_order_id = $1",
                client_order_id,
                state,
                filled_quantity,
                average_price,
                known_time,
            )
            for fill_id, quantity, price, latency in fills:
                await conn.execute(
                    "INSERT INTO trading.fills (fill_id, client_order_id, quantity, price, "
                    "latency_ms, "
                    "known_time) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING",
                    fill_id,
                    client_order_id,
                    quantity,
                    price,
                    latency,
                    known_time,
                )

    async def transitions_of(
        self, ctx: TenantContext, client_order_id: str
    ) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT seq, from_state, event, to_state, known_time FROM "
                "trading.order_transitions "
                "WHERE client_order_id = $1 ORDER BY seq",
                client_order_id,
            )
        return [_plain(r) for r in rows]

    # --- policy -------------------------------------------------------------------------------

    async def get_policy(self, ctx: TenantContext) -> dict[str, Any] | None:
        """The tenant's trading policy, or None when it has never been set (trading is then off)."""
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT trading_enabled, disclosure_acknowledged_at, limits, version, "
                "updated_by, updated_known_time FROM trading.policies"
            )
        if row is None:
            return None
        limits = row["limits"]
        return {
            "trading_enabled": bool(row["trading_enabled"]),
            "disclosure_acknowledged_at": row["disclosure_acknowledged_at"],
            "limits": json.loads(limits) if isinstance(limits, str) else dict(limits),
            "version": int(row["version"]),
            "updated_by": row["updated_by"],
            "updated_known_time": row["updated_known_time"],
        }

    async def save_policy(
        self,
        ctx: TenantContext,
        *,
        trading_enabled: bool,
        limits: dict[str, Any],
        acknowledged_at: datetime | None,
        updated_by: uuid.UUID,
        at: datetime,
    ) -> int:
        """Create or replace the policy and return its new version. Every change bumps the version
        so a replay can say which policy was in force."""
        async with with_tenant(self._pool, ctx) as conn:
            return int(
                await conn.fetchval(
                    "INSERT INTO trading.policies (trading_enabled, disclosure_acknowledged_at, "
                    "limits, updated_by, updated_known_time) VALUES ($1, $2, $3::jsonb, $4, $5) "
                    "ON CONFLICT (tenant_id) DO UPDATE SET "
                    "trading_enabled = EXCLUDED.trading_enabled, "
                    "disclosure_acknowledged_at = COALESCE(EXCLUDED.disclosure_acknowledged_at, "
                    "trading.policies.disclosure_acknowledged_at), limits = EXCLUDED.limits, "
                    "version = trading.policies.version + 1, updated_by = EXCLUDED.updated_by, "
                    "updated_known_time = EXCLUDED.updated_known_time RETURNING version",
                    trading_enabled,
                    acknowledged_at,
                    json.dumps(limits),
                    updated_by,
                    at,
                )
            )

    # --- positions ----------------------------------------------------------------------------

    async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]:
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT * FROM trading.positions WHERE quantity <> 0 OR realised_pnl <> 0 ORDER "
                "BY symbol"
            )
        return [_plain(r) for r in rows]

    async def fills_with_sides(self, ctx: TenantContext) -> list[dict[str, Any]]:
        """Every fill with its order's symbol and side, in the order they happened."""
        async with with_tenant(self._pool, ctx) as conn:
            rows = await conn.fetch(
                "SELECT f.fill_id, f.quantity, f.price, f.known_time, o.symbol, o.side "
                "FROM trading.fills f JOIN trading.orders o USING (tenant_id, client_order_id) "
                "ORDER BY f.known_time, f.fill_id"
            )
        return [_plain(r) for r in rows]

    async def save_position(
        self,
        ctx: TenantContext,
        symbol: str,
        quantity: int,
        average_cost: float,
        realised: float,
        at: datetime,
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO trading.positions (symbol, quantity, average_cost, realised_pnl, "
                "updated_known_time) VALUES ($1, $2, $3, $4, $5) "
                "ON CONFLICT (tenant_id, symbol) DO UPDATE "
                "SET "
                "quantity = EXCLUDED.quantity, average_cost = EXCLUDED.average_cost, "
                "realised_pnl = EXCLUDED.realised_pnl, updated_known_time = "
                "EXCLUDED.updated_known_time",
                symbol,
                quantity,
                average_cost,
                realised,
                at,
            )

    # --- kill switch --------------------------------------------------------------------------

    async def killswitch(self, ctx: TenantContext) -> dict[str, Any]:
        async with with_tenant(self._pool, ctx) as conn:
            row = await conn.fetchrow(
                "SELECT active, reason, changed_by, changed_known_time FROM trading.killswitch "
                "WHERE id = 1"
            )
        return (
            _plain(row)
            if row
            else {"active": False, "reason": "", "changed_by": "", "changed_known_time": None}
        )

    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str, at: datetime
    ) -> None:
        """Set the switch and append to its audit trail in one transaction."""
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO trading.killswitch (id, active, reason, changed_by, "
                "changed_known_time) VALUES (1, $1, $2, $3, $4) ON CONFLICT (tenant_id, id) "
                "DO UPDATE SET active = EXCLUDED.active, reason = EXCLUDED.reason, "
                "changed_by = EXCLUDED.changed_by, "
                "changed_known_time = EXCLUDED.changed_known_time",
                active,
                reason,
                by,
                at,
            )
            await conn.execute(
                "INSERT INTO trading.killswitch_audit (active, reason, changed_by, known_time) "
                "VALUES ($1, $2, $3, $4)",
                active,
                reason,
                by,
                at,
            )

    # --- reconciliation and market data -------------------------------------------------------

    async def record_reconciliation(
        self, ctx: TenantContext, run_id: str, at: datetime, mismatches: list[dict[str, Any]]
    ) -> None:
        async with with_tenant(self._pool, ctx) as conn:
            await conn.execute(
                "INSERT INTO trading.reconciliations (run_id, known_time, mismatches, "
                "trading_allowed) "
                "VALUES ($1, $2, $3::jsonb, $4) ON CONFLICT (tenant_id, run_id) DO NOTHING",
                run_id,
                at,
                json.dumps(mismatches),
                not mismatches,
            )

    async def market_snapshot(self, symbol: str) -> MarketSnapshot | None:
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT close, volume FROM market.bars_1d WHERE symbol = $1 ORDER BY bar_start "
                "DESC LIMIT 21",
                symbol,
            )
        if len(rows) < 2:
            return None
        volumes = [float(r["volume"]) for r in rows[:20]]
        return MarketSnapshot(
            symbol=symbol,
            last_close=float(rows[0]["close"]),
            previous_close=float(rows[1]["close"]),
            average_volume_20d=sum(volumes) / len(volumes),
        )


def _plain(row: Any) -> dict[str, Any]:
    out: dict[str, Any] = dict(row)
    for key, value in list(out.items()):
        if isinstance(value, str) and key in {"rationale", "risk_results", "mismatches"}:
            out[key] = json.loads(value)
    return out
