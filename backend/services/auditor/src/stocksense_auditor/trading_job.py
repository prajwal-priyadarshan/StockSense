"""Turn the latest beliefs into trade proposals, risk-check them, and store them (PHASE-07 §6.1).

Proposals are made after the close for the next session. So the Risk Warden's market-status rule
checks the opening window (09:30, inside the session) rather than the current time, and the broker
re-checks the real session when the order is sent.

Two inputs are not in the database yet, so they are assumed and labelled here: each symbol is its
own sector until sector data is loaded (a single shared bucket would reject every proposal), and
the circuit band is taken as 20% either side of the prior close.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from stocksense_data_access import (
    BeliefRepository,
    ForecastsRepository,
    PostgresPool,
    TradingRepository,
)
from stocksense_tenancy import TenantContext
from stocksense_trading.platform_switch import PlatformSwitch
from stocksense_trading.policy import PolicyProposal, TradingPolicy, propose
from stocksense_trading.positions import Position, portfolio_pnl
from stocksense_trading.risk import (
    PortfolioContext,
    Proposal,
    RiskLimits,
    approved,
    evaluate_all,
    limits_from_policy,
)
from stocksense_trading.state import State

NEXT_SESSION_OPEN = time(9, 30)  # a representative time inside the next session
CIRCUIT_BAND = 0.20
APPROVAL_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class CreatedProposal:
    proposal_id: str
    symbol: str
    side: str
    state: str


def _proposal_id(tenant_id: str, key: str, as_of: str) -> str:
    """Includes the tenant, so two tenants proposing the same trade get different ids (and
    different `trade-{id}` workflows)."""
    return hashlib.sha256(f"{tenant_id}|{key}|{as_of}".encode()).hexdigest()[:32]


def _quantiles_for(forecasts: list[Any], horizon: int) -> dict[float, float] | None:
    for forecast in forecasts:
        if forecast.model == "belief_v1" and forecast.horizon == horizon:
            return {float(k): float(v) for k, v in forecast.quantiles.items()}
    return None


async def propose_trades(
    pool: PostgresPool,
    ctx: TenantContext,
    now: datetime,
    *,
    policy: TradingPolicy | None = None,
    limits: RiskLimits | None = None,
    trading_repo: Any = None,
    platform: PlatformSwitch | None = None,
) -> list[CreatedProposal]:
    pol = policy or TradingPolicy()
    repo: Any = trading_repo if trading_repo is not None else TradingRepository(pool)

    # The tenant's own policy decides whether it trades at all and under which limits (H-03,
    # H-04). No row means trading is off. The platform switch halts every tenant (H-05).
    stored = await repo.get_policy(ctx)
    if stored is None or not stored["trading_enabled"]:
        return []
    if platform is not None and platform.active:
        return []
    lim = limits or limits_from_policy(stored["limits"])
    forecasts = ForecastsRepository(pool)
    positions = {
        p["symbol"]: Position(
            p["symbol"], int(p["quantity"]), float(p["average_cost"]), float(p["realised_pnl"])
        )
        for p in await repo.positions(ctx)
    }

    # The daily-loss monitor runs first: a breach switches trading off before anything is proposed.
    loss_context = await _portfolio_context(repo, positions, snapshot_marks={})
    if loss_context.daily_pnl <= -lim.max_daily_loss:
        kill = await repo.killswitch(ctx)
        if not kill["active"]:
            await repo.set_killswitch(
                ctx,
                active=True,
                reason=f"daily P&L {loss_context.daily_pnl:,.0f} breached the "
                f"{lim.max_daily_loss:,.0f} limit",
                by="system",
                at=now,
            )
        return []

    created: list[CreatedProposal] = []
    for belief in await BeliefRepository(pool).latest_beliefs():
        symbol = str(belief["symbol"])
        snapshot = await repo.market_snapshot(symbol)
        if snapshot is None:
            continue
        quantiles = _quantiles_for(
            await forecasts.latest_for_symbol(symbol), int(belief["horizon"])
        )
        if quantiles is None:
            continue
        holding = positions.get(symbol, Position(symbol)).quantity
        drafted = propose(
            policy=pol,
            belief=belief,
            quantiles=quantiles,
            last_price=snapshot.last_close,
            lot_size=1,
            holding=holding,
        )
        if drafted is None:
            continue
        results = evaluate_all(
            _risk_proposal(drafted, snapshot, belief),
            await _portfolio_context(repo, positions, snapshot_marks={symbol: snapshot.last_close}),
            lim,
        )
        state = State.RISK_CHECKED if approved(results) else State.REJECTED
        proposal_id = _proposal_id(
            str(ctx.tenant_id), drafted.proposal_key, str(belief["issue_date"])
        )
        inserted = await repo.insert_proposal(
            ctx,
            {
                "proposal_id": proposal_id,
                "proposal_key": drafted.proposal_key,
                "symbol": symbol,
                "side": drafted.side,
                "horizon": drafted.horizon,
                "quantity": drafted.quantity,
                "limit_price": drafted.limit_price,
                "notional": drafted.notional,
                "state": state.value,
                "policy_version": pol.version,
                "rationale": dict(drafted.rationale),
                "created_known_time": now,
                "expires_at": now + APPROVAL_TTL,
            },
        )
        if not inserted:
            continue  # a live proposal for this key already exists
        await repo.set_proposal_state(
            ctx,
            proposal_id,
            state.value,
            risk_results=[r.__dict__ for r in results],
        )
        if state is State.RISK_CHECKED:
            created.append(CreatedProposal(proposal_id, symbol, drafted.side, state.value))
    return created


def _risk_proposal(drafted: PolicyProposal, snapshot: Any, belief: Mapping[str, Any]) -> Proposal:
    side = drafted.side
    previous = snapshot.previous_close
    return Proposal(
        symbol=drafted.symbol,
        side=side,  # type: ignore[arg-type]
        quantity=drafted.quantity,
        limit_price=drafted.limit_price,
        last_price=snapshot.last_close,
        notional=drafted.notional,
        sector=drafted.symbol,  # each symbol its own sector until sector data is loaded
        session_time=NEXT_SESSION_OPEN,
        in_fo_ban=False,  # the F&O ban list is not loaded yet; see the module note
        circuit_low=previous * (1 - CIRCUIT_BAND),
        circuit_high=previous * (1 + CIRCUIT_BAND),
        average_volume=snapshot.average_volume_20d,
        lot_size=1,
        belief_actionable=not bool(belief.get("no_edge")),
        belief_scenario="rerate" if side == "buy" else "derate",
    )


async def _portfolio_context(
    repo: TradingRepository, positions: Mapping[str, Position], snapshot_marks: Mapping[str, float]
) -> PortfolioContext:
    marks = dict(snapshot_marks)
    for symbol in positions:
        if symbol not in marks:
            snap = await repo.market_snapshot(symbol)
            if snap is not None:
                marks[symbol] = snap.last_close
    realised, unrealised = portfolio_pnl(list(positions.values()), marks)
    values = {s: p.value(marks[s]) for s, p in positions.items() if s in marks and p.quantity}
    return PortfolioContext(
        position_values=values,
        sector_values={s: v for s, v in values.items()},
        daily_pnl=realised + unrealised,
    )


__all__ = ["CreatedProposal", "propose_trades"]
