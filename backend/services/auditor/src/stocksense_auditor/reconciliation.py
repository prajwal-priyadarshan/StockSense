"""Position reconciliation (PHASE-07 §6.5). Positions are rebuilt from the fills in the ledger and
compared with the stored positions. Any difference is recorded, and the kill switch is switched on,
so trading stops until a person investigates. Continuing on a disagreement is how an account drifts
from what the system believes it holds.

The simulated broker keeps no state of its own, so the comparison here is ledger against ledger.
Against a real broker (Phase 08) the same function would compare with the broker's reported
positions instead."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from stocksense_tenancy import TenantContext
from stocksense_trading.positions import Position
from stocksense_trading.reconcile import Mismatch, reconcile


class ReconcileStore(Protocol):
    async def fills_with_sides(self, ctx: TenantContext) -> list[dict[str, Any]]: ...
    async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]: ...
    async def record_reconciliation(
        self, ctx: TenantContext, run_id: str, at: datetime, mismatches: list[dict[str, Any]]
    ) -> None: ...
    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str, at: datetime
    ) -> None: ...


async def reconcile_positions(
    store: ReconcileStore, ctx: TenantContext, now: datetime
) -> list[Mismatch]:
    rebuilt: dict[str, Position] = {}
    for fill in await store.fills_with_sides(ctx):
        symbol = str(fill["symbol"])
        sign = 1 if fill["side"] == "buy" else -1
        position = rebuilt.get(symbol, Position(symbol))
        rebuilt[symbol] = position.apply_fill(sign * int(fill["quantity"]), float(fill["price"]))

    stored = {str(p["symbol"]): int(p["quantity"]) for p in await store.positions(ctx)}
    expected = {symbol: position.quantity for symbol, position in rebuilt.items()}
    mismatches = reconcile({}, {}, expected, stored)

    run_id = f"recon-{now.isoformat()}"
    await store.record_reconciliation(ctx, run_id, now, [_as_dict(m) for m in mismatches])
    if mismatches:
        await store.set_killswitch(
            ctx,
            active=True,
            reason=f"reconciliation found {len(mismatches)} mismatch(es); trading paused",
            by="system",
            at=now,
        )
    return mismatches


def _as_dict(m: Mismatch) -> dict[str, Any]:
    return {"kind": m.kind, "key": m.key, "oms": m.oms, "broker": m.broker}
