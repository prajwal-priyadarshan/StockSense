"""Activities for trade proposals (PHASE-07 §6.2): every write the approval workflow needs.

Every activity is idempotent: a retried submission finds the order already past `approved` and
does nothing. The kill switch is checked inside the submit activity, so it is read again on every
attempt. The workflow that sequences these lives in `trading.py`.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from stocksense_clock import IST, LiveClock
from stocksense_config import Settings
from stocksense_data_access import PostgresPool, RedisClient, TradingRepository
from stocksense_tenancy import TenantContext
from stocksense_trading.killswitch import KillSwitch
from stocksense_trading.oms import OrderBook
from stocksense_trading.platform_switch import read_platform_switch
from stocksense_trading.positions import Position
from stocksense_trading.simbroker import Market, SimBroker
from stocksense_trading.state import Event, State, transition
from temporalio import activity

DEFAULT_TTL_SECONDS = 600  # approval window; an unanswered proposal expires after this


@dataclass(frozen=True)
class ProposalRef:
    proposal_id: str
    tenant_id: str  # carried through the workflow so every activity acts for exactly one tenant
    ttl_seconds: int = DEFAULT_TTL_SECONDS


def _ctx(ref: ProposalRef) -> TenantContext:
    return TenantContext.for_system(uuid.UUID(ref.tenant_id))


def _pool() -> PostgresPool:
    return PostgresPool(Settings().postgres_dsn)


def _state_of(proposal: dict[str, Any]) -> str:
    return str(proposal["state"])


@activity.defn(name="trade_request_approval")
async def trade_request_approval(ref: ProposalRef) -> str:
    """Move a risk-checked proposal to awaiting approval. Returns the deadline."""
    pool = _pool()
    await pool.open()
    try:
        repo = TradingRepository(pool)
        proposal = await repo.get_proposal(_ctx(ref), ref.proposal_id)
        if proposal is None:
            raise LookupError(f"unknown proposal {ref.proposal_id}")
        if _state_of(proposal) == State.RISK_CHECKED.value:
            await repo.set_proposal_state(_ctx(ref), ref.proposal_id, State.AWAITING_APPROVAL.value)
        return (LiveClock().now() + timedelta(seconds=ref.ttl_seconds)).isoformat()
    finally:
        await pool.close()


@activity.defn(name="trade_finish_without_approval")
async def trade_finish_without_approval(ref: ProposalRef, outcome: str, by: str) -> str:
    """Terminal non-execution: `expired` at the deadline, or `rejected` by a person."""
    if outcome not in (State.EXPIRED.value, State.REJECTED.value):
        raise ValueError(f"unexpected outcome {outcome}")
    pool = _pool()
    await pool.open()
    try:
        repo = TradingRepository(pool)
        current = await repo.get_proposal(_ctx(ref), ref.proposal_id)
        if current and _state_of(current) == State.AWAITING_APPROVAL.value:
            await repo.set_proposal_state(
                _ctx(ref),
                ref.proposal_id,
                outcome,
                decided_by=by,
                decided_at=LiveClock().now(),
            )
        return outcome
    finally:
        await pool.close()


@activity.defn(name="trade_mark_approved")
async def trade_mark_approved(ref: ProposalRef, by: str) -> None:
    pool = _pool()
    await pool.open()
    try:
        repo = TradingRepository(pool)
        current = await repo.get_proposal(_ctx(ref), ref.proposal_id)
        if current and _state_of(current) == State.AWAITING_APPROVAL.value:
            await repo.set_proposal_state(
                _ctx(ref),
                ref.proposal_id,
                State.APPROVED.value,
                decided_by=by,
                decided_at=LiveClock().now(),
            )
    finally:
        await pool.close()


@activity.defn(name="trade_submit")
async def trade_submit(ref: ProposalRef) -> str:
    """Submit an approved proposal. Idempotent: any state other than approved returns as-is."""
    pool = _pool()
    await pool.open()
    try:
        return await submit_proposal(pool, _ctx(ref), ref.proposal_id, LiveClock().now())
    finally:
        await pool.close()


async def submit_proposal(
    pool: PostgresPool, ctx: TenantContext, proposal_id: str, now: datetime
) -> str:
    repo = TradingRepository(pool)
    proposal = await repo.get_proposal(ctx, proposal_id)
    if proposal is None:
        raise LookupError(f"unknown proposal {proposal_id}")
    if _state_of(proposal) != State.APPROVED.value:
        return _state_of(proposal)

    book = OrderBook()
    order = book.create(
        proposal_id=proposal_id,
        symbol=proposal["symbol"],
        side=proposal["side"],
        quantity=int(proposal["quantity"]),
        limit_price=float(proposal["limit_price"]),
    )
    # The proposal is already approved in the ledger, so the in-memory order starts there. Without
    # this the OMS would see a freshly created order and refuse to submit it.
    order.state = State.APPROVED
    await repo.insert_order(
        ctx,
        {
            "client_order_id": order.client_order_id,
            "proposal_id": proposal_id,
            "symbol": order.symbol,
            "side": order.side,
            "quantity": order.quantity,
            "limit_price": order.limit_price,
            "state": State.APPROVED.value,
        },
    )
    kill = await repo.killswitch(ctx)
    redis = RedisClient(Settings().redis_url)
    try:
        platform = await read_platform_switch(redis)
    finally:
        await redis.close()
    # Either switch stops an order: the tenant's own, or the platform's (a tenant cannot lift it).
    switch = KillSwitch(
        active=bool(kill["active"]) or platform.active,
        reason=str(kill["reason"]) if kill["active"] else f"platform halt: {platform.reason}",
    )
    snapshot = await repo.market_snapshot(order.symbol)
    if snapshot is None:
        raise LookupError(f"no daily bars for {order.symbol}")
    market = _market(snapshot, now)

    before = len(order.transitions)
    result = book.submit(
        order.client_order_id,
        kill_switch=switch,
        broker=SimBroker(),
        market=market,
    )
    new_transitions = [t for t in result.transitions[before:]]
    fills = _fills_from(result.filled_quantity, result.average_price, order.client_order_id, now)
    await repo.record_order_change(
        ctx,
        order.client_order_id,
        transitions=new_transitions,
        state=result.state.value,
        filled_quantity=result.filled_quantity,
        average_price=result.average_price,
        fills=fills,
        known_time=now,
    )
    await repo.set_proposal_state(ctx, proposal_id, result.state.value)
    if result.filled_quantity:
        await _apply_fills_to_position(repo, ctx, order.symbol, order.side, fills, now)
    return result.state.value


def _market(snapshot: Any, now: datetime) -> Market:
    last = snapshot.last_close
    return Market(
        last_price=last,
        average_volume=snapshot.average_volume_20d,
        lot_size=1,  # cash equity; F&O lot sizes are out of scope for v1
        tick_size=0.05,
        band_low=round(last * 0.9, 2),
        band_high=round(last * 1.1, 2),
        session_time=now.astimezone(IST).time(),
    )


def _fills_from(
    quantity: int, price: float | None, client_order_id: str, now: datetime
) -> list[tuple[str, int, float, float]]:
    if not quantity or price is None:
        return []
    fill_id = hashlib.sha256(
        f"{client_order_id}|{quantity}|{now.isoformat()}".encode()
    ).hexdigest()[:32]
    return [(fill_id, quantity, price, 0.0)]


async def _apply_fills_to_position(
    repo: TradingRepository,
    ctx: TenantContext,
    symbol: str,
    side: str,
    fills: list[tuple[str, int, float, float]],
    now: datetime,
) -> None:
    current = next((p for p in await repo.positions(ctx) if p["symbol"] == symbol), None)
    position = Position(
        symbol,
        int(current["quantity"]) if current else 0,
        float(current["average_cost"]) if current else 0.0,
        float(current["realised_pnl"]) if current else 0.0,
    )
    sign = 1 if side == "buy" else -1
    for _, quantity, price, _ in fills:
        position = position.apply_fill(sign * quantity, price)
    await repo.save_position(
        ctx, symbol, position.quantity, position.average_cost, position.realised_pnl, now
    )


async def cancel_open_orders(pool: PostgresPool, ctx: TenantContext, now: datetime) -> list[str]:
    """Kill switch: cancel every order that is approved or resting, and return their ids. Orders
    already filled or terminal are left alone, because there is nothing left to cancel."""
    repo = TradingRepository(pool)
    cancelled: list[str] = []
    for row in await repo.list_orders(ctx, 500):
        if row["state"] not in (
            State.APPROVED.value,
            State.SUBMITTED.value,
            State.PARTIALLY_FILLED.value,
        ):
            continue
        event = (
            Event.KILL_SWITCH if row["state"] == State.APPROVED.value else Event.CANCEL_CONFIRMED
        )
        new_state = transition(State(row["state"]), event)
        await repo.record_order_change(
            ctx,
            row["client_order_id"],
            transitions=[(str(row["state"]), event.value, new_state.value)],
            state=new_state.value,
            filled_quantity=int(row["filled_quantity"]),
            average_price=row["average_price"],
            fills=[],
            known_time=now,
        )
        await repo.set_proposal_state(ctx, str(row["proposal_id"]), new_state.value)
        cancelled.append(str(row["client_order_id"]))
    return cancelled
