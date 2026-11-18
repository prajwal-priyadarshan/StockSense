"""Paper-trading API (PHASE-07 §6.7). Nothing here can send a live order. Approval and rejection are
signals to the proposal's workflow, so the state machine stays the only path to submission. The
kill switch needs the password again, so a stolen session cannot switch trading on or off."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from stocksense_agents.proposal_sanity import check_proposal_sanity
from stocksense_clock import IST
from stocksense_trading.policy import PolicyProposal, TradingPolicy
from stocksense_trading.positions import Position, portfolio_pnl

from stocksense_gateway.audit import audit_after, audit_before
from stocksense_gateway.auth import require_trader
from stocksense_gateway.auth import tenant_of as ctx_of

router = APIRouter()
_POLICY = TradingPolicy()  # the only policy version that exists; see packages/trading/policy.py


class KillSwitchIn(BaseModel):
    active: bool
    reason: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


def _as_policy_proposal(row: dict[str, Any]) -> PolicyProposal:
    return PolicyProposal(
        proposal_key=f"{row['symbol']}|{row['side']}|{row['horizon']}",
        symbol=row["symbol"],
        side=row["side"],
        horizon=row["horizon"],
        quantity=row["quantity"],
        limit_price=row["limit_price"],
        notional=row["notional"],
        rationale=row["rationale"] or {},
    )


async def _sanity_challenges(state: Any, row: dict[str, Any]) -> list[dict[str, Any]]:
    """The Skeptic's proposal_sanity check (PHASE-07 §15 handoff), re-run fresh against the
    *current* belief every time a proposal is shown or decided - advisory on a list, a hard gate
    on approval (see `_decide`). Never touches the Temporal workflow or its already-verified
    approve/reject/expire/kill-switch paths; this is a REST-layer check, before a signal is ever
    sent."""
    beliefs = await state.beliefs_repo.latest_beliefs(row["symbol"])
    current = next((b for b in beliefs if b["horizon"] == row["horizon"]), None)
    challenges = check_proposal_sanity(
        _as_policy_proposal(row),
        _POLICY,
        current_belief=current,
        as_of=state.clock.now().astimezone(IST).date(),
    )
    return [{"check": c.check, "action": c.action, "factor": c.factor} for c in challenges]


def _public_proposal(row: dict[str, Any], sanity: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "proposal_id": row["proposal_id"],
        "symbol": row["symbol"],
        "side": row["side"],
        "horizon": row["horizon"],
        "quantity": row["quantity"],
        "limit_price": row["limit_price"],
        "notional": row["notional"],
        "state": row["state"],
        "policy_version": row["policy_version"],
        "rationale": row["rationale"],
        "risk_results": row["risk_results"],
        "proposal_sanity": sanity,
        "expires_at": row["expires_at"].isoformat(),
        "decided_by": row["decided_by"],
    }


@router.get("/proposals")
async def list_proposals(request: Request, state: str | None = None) -> list[dict[str, Any]]:
    app_state = request.app.state.app_state
    ctx = ctx_of(request)
    rows = await app_state.trading_repo.list_proposals(ctx, state)
    return [_public_proposal(r, await _sanity_challenges(app_state, r)) for r in rows]


@router.get("/proposals/{proposal_id}")
async def get_proposal(proposal_id: str, request: Request) -> dict[str, Any]:
    app_state = request.app.state.app_state
    ctx = ctx_of(request)
    row = await app_state.trading_repo.get_proposal(ctx, proposal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="unknown proposal")
    return _public_proposal(row, await _sanity_challenges(app_state, row))


async def _decide(request: Request, proposal_id: str, decision: str) -> dict[str, Any]:
    state = request.app.state.app_state
    ctx = require_trader(request)
    by = str(ctx.user_id)  # who decided, for the audit trail
    row = await state.trading_repo.get_proposal(ctx, proposal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="unknown proposal")
    if row["state"] != "awaiting_approval":
        raise HTTPException(
            status_code=409, detail=f"proposal is {row['state']}, not awaiting approval"
        )
    if decision == "approve":
        sanity = await _sanity_challenges(state, row)
        blocking = [c for c in sanity if c["action"] == "block"]
        if blocking:
            raise HTTPException(
                status_code=409,
                detail=f"proposal_sanity blocks approval: {[c['check'] for c in blocking]}",
            )
    await audit_before(
        request,
        ctx,
        f"proposal.{decision}",
        target=proposal_id,
        after={"symbol": row.get("symbol"), "side": row.get("side")},
    )
    await state.signal_proposal(proposal_id, decision, by)
    return {"proposal_id": proposal_id, "signal": decision, "status": "sent"}


@router.post("/proposals/{proposal_id}/approve", status_code=202)
async def approve(proposal_id: str, request: Request) -> dict[str, Any]:
    return await _decide(request, proposal_id, "approve")


@router.post("/proposals/{proposal_id}/reject", status_code=202)
async def reject(proposal_id: str, request: Request) -> dict[str, Any]:
    return await _decide(request, proposal_id, "reject")


@router.get("/orders")
async def list_orders(
    request: Request, limit: int = Query(default=50, ge=1, le=200)
) -> list[dict[str, Any]]:
    rows = await request.app.state.app_state.trading_repo.list_orders(ctx_of(request), limit)
    return [
        {
            "client_order_id": r["client_order_id"],
            "proposal_id": r["proposal_id"],
            "symbol": r["symbol"],
            "side": r["side"],
            "quantity": r["quantity"],
            "state": r["state"],
            "filled_quantity": r["filled_quantity"],
            "average_price": r["average_price"],
        }
        for r in rows
    ]


@router.get("/orders/{client_order_id}")
async def get_order(client_order_id: str, request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    order = await state.trading_repo.get_order(ctx, client_order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="unknown order")
    steps = await state.trading_repo.transitions_of(ctx, client_order_id)
    return {
        "client_order_id": order["client_order_id"],
        "state": order["state"],
        "filled_quantity": order["filled_quantity"],
        "average_price": order["average_price"],
        "transitions": [
            {"from": s["from_state"], "event": s["event"], "to": s["to_state"]} for s in steps
        ],
    }


@router.get("/portfolio")
async def portfolio(request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    ctx = ctx_of(request)
    rows = await state.trading_repo.positions(ctx)
    positions = [
        Position(
            str(r["symbol"]), int(r["quantity"]), float(r["average_cost"]), float(r["realised_pnl"])
        )
        for r in rows
    ]
    marks: dict[str, float] = {}
    for position in positions:
        snap = await state.trading_repo.market_snapshot(position.symbol)
        if snap is not None:
            marks[position.symbol] = snap.last_close
    realised, unrealised = portfolio_pnl(positions, marks)
    return {
        "as_of": state.clock.now().astimezone(IST).date().isoformat(),
        "realised_pnl": round(realised, 2),
        "unrealised_pnl": round(unrealised, 2),
        "positions": [
            {
                "symbol": p.symbol,
                "quantity": p.quantity,
                "average_cost": round(p.average_cost, 4),
                "mark": marks.get(p.symbol),
                "unrealised_pnl": round(p.unrealised_pnl(marks[p.symbol]), 2)
                if p.symbol in marks
                else None,
            }
            for p in positions
        ],
    }


@router.get("/killswitch")
async def get_killswitch(request: Request) -> dict[str, Any]:
    current: dict[str, Any] = await request.app.state.app_state.trading_repo.killswitch(
        ctx_of(request)
    )
    return current


@router.post("/killswitch")
async def set_killswitch(body: KillSwitchIn, request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    if not state.reauthenticate(body.password):
        raise HTTPException(status_code=403, detail="re-authentication failed")
    ctx = require_trader(request)
    cancelled = await state.set_killswitch(
        ctx, active=body.active, reason=body.reason, by=str(ctx.user_id)
    )
    await audit_after(
        request,
        ctx,
        "killswitch.on" if body.active else "killswitch.off",
        target="trading",
        after={"reason": body.reason, "cancelled_orders": len(cancelled)},
    )
    return {"active": body.active, "cancelled_orders": cancelled}


class TradingPolicyIn(BaseModel):
    trading_enabled: bool
    acknowledge_risk: bool = False
    limits: dict[str, float] = {}


@router.get("/tenant/trading")
async def get_trading_policy(request: Request) -> dict[str, Any]:
    """The workspace's trading switch and its limits, with the platform maxima beside them."""
    from stocksense_trading.risk import PLATFORM_MAXIMA, limits_from_policy

    state = request.app.state.app_state
    ctx = ctx_of(request)
    stored = await state.trading_repo.get_policy(ctx)
    limits = limits_from_policy(stored["limits"] if stored else {})
    return {
        "trading_enabled": bool(stored and stored["trading_enabled"]),
        "disclosure_acknowledged_at": (
            stored["disclosure_acknowledged_at"].isoformat()
            if stored and stored["disclosure_acknowledged_at"]
            else None
        ),
        "version": stored["version"] if stored else 0,
        "limits": limits.__dict__ | {"session_open": None, "session_close": None},
        "platform_maximum": PLATFORM_MAXIMA.__dict__
        | {"session_open": None, "session_close": None},
    }


@router.put("/tenant/trading")
async def put_trading_policy(body: TradingPolicyIn, request: Request) -> dict[str, Any]:
    """Enable or disable trading and set limits. Owners only. Enabling needs the risk disclosure
    acknowledged; limits may be tightened but never raised past the platform maximum."""
    from stocksense_trading.risk import limits_from_policy

    state = request.app.state.app_state
    ctx = ctx_of(request)
    if ctx.role.value != "owner":
        raise HTTPException(status_code=403, detail="only the workspace owner can change trading")
    if body.trading_enabled and not body.acknowledge_risk:
        raise HTTPException(
            status_code=422,
            detail="enabling trading requires acknowledging the risk disclosure "
            "(acknowledge_risk: true)",
        )
    try:
        limits_from_policy(body.limits)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    before = await state.trading_repo.get_policy(ctx)
    now = state.clock.now()
    await audit_before(
        request,
        ctx,
        "trading.enabled" if body.trading_enabled else "trading.disabled",
        target="trading",
        after={"limits": body.limits},
    )
    version = await state.trading_repo.save_policy(
        ctx,
        trading_enabled=body.trading_enabled,
        limits=body.limits,
        acknowledged_at=now if body.trading_enabled and body.acknowledge_risk else None,
        updated_by=ctx.user_id,
        at=now,
    )
    return {
        "trading_enabled": body.trading_enabled,
        "version": version,
        "was_enabled": bool(before and before["trading_enabled"]),
    }
