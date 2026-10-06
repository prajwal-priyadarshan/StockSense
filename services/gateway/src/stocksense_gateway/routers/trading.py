"""Paper-trading API (PHASE-07 §6.7). Nothing here can send a live order. Approval and rejection are
signals to the proposal's workflow, so the state machine stays the only path to submission. The
kill switch needs the password again, so a stolen session cannot switch trading on or off."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from stocksense_clock import IST
from stocksense_trading.positions import Position, portfolio_pnl

router = APIRouter()


class KillSwitchIn(BaseModel):
    active: bool
    reason: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


def _public_proposal(row: dict[str, Any]) -> dict[str, Any]:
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
        "expires_at": row["expires_at"].isoformat(),
        "decided_by": row["decided_by"],
    }


@router.get("/proposals")
async def list_proposals(request: Request, state: str | None = None) -> list[dict[str, Any]]:
    rows = await request.app.state.app_state.trading_repo.list_proposals(state)
    return [_public_proposal(r) for r in rows]


@router.get("/proposals/{proposal_id}")
async def get_proposal(proposal_id: str, request: Request) -> dict[str, Any]:
    row = await request.app.state.app_state.trading_repo.get_proposal(proposal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="unknown proposal")
    return _public_proposal(row)


async def _decide(request: Request, proposal_id: str, decision: str, by: str) -> dict[str, Any]:
    state = request.app.state.app_state
    row = await state.trading_repo.get_proposal(proposal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="unknown proposal")
    if row["state"] != "awaiting_approval":
        raise HTTPException(
            status_code=409, detail=f"proposal is {row['state']}, not awaiting approval"
        )
    await state.signal_proposal(proposal_id, decision, by)
    return {"proposal_id": proposal_id, "signal": decision, "status": "sent"}


@router.post("/proposals/{proposal_id}/approve", status_code=202)
async def approve(proposal_id: str, request: Request) -> dict[str, Any]:
    return await _decide(request, proposal_id, "approve", request.app.state.app_state.operator)


@router.post("/proposals/{proposal_id}/reject", status_code=202)
async def reject(proposal_id: str, request: Request) -> dict[str, Any]:
    return await _decide(request, proposal_id, "reject", request.app.state.app_state.operator)


@router.get("/orders")
async def list_orders(
    request: Request, limit: int = Query(default=50, ge=1, le=200)
) -> list[dict[str, Any]]:
    rows = await request.app.state.app_state.trading_repo.list_orders(limit)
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
    order = await state.trading_repo.get_order(client_order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="unknown order")
    steps = await state.trading_repo.transitions_of(client_order_id)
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
    rows = await state.trading_repo.positions()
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
    current: dict[str, Any] = await request.app.state.app_state.trading_repo.killswitch()
    return current


@router.post("/killswitch")
async def set_killswitch(body: KillSwitchIn, request: Request) -> dict[str, Any]:
    state = request.app.state.app_state
    if not state.reauthenticate(body.password):
        raise HTTPException(status_code=403, detail="re-authentication failed")
    cancelled = await state.set_killswitch(
        active=body.active, reason=body.reason, by=state.operator
    )
    return {"active": body.active, "cancelled_orders": cancelled}
