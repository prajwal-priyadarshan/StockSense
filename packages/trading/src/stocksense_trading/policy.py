"""The trading policy: from a belief to a sized proposal (PHASE-07 §6.1). It is versioned, so a
change to the policy shows up in the replay that uses it.

v1 opens long positions only, when re-rating is likely, the belief clears the no-edge checks, and
no Skeptic challenge blocks it. A long position is closed when de-rating becomes likely. Size comes
from the belief's own quantiles: the quantity is the one whose loss at the 10% quantile matches the
per-trade risk budget, rounded down to whole lots and capped by notional.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

POLICY_VERSION = "policy-v1"


@dataclass(frozen=True)
class TradingPolicy:
    version: str = POLICY_VERSION
    horizons: tuple[int, ...] = (5,)
    min_rerate_probability: float = 0.55
    min_derate_probability_to_exit: float = 0.40
    min_total_weight: float = 0.5
    risk_budget_per_trade: float = 5_000.0
    max_notional_per_trade: float = 200_000.0


@dataclass(frozen=True)
class PolicyProposal:
    proposal_key: str  # one active proposal per (symbol, side, horizon)
    symbol: str
    side: str
    horizon: int
    quantity: int
    limit_price: float
    notional: float
    rationale: Mapping[str, Any] = field(default_factory=dict)


def _blocking(challenges: list[str]) -> bool:
    """Challenges are stored as "check (action)", so a block is recognised by its action."""
    return any("(block)" in c for c in challenges)


def propose(
    *,
    policy: TradingPolicy,
    belief: Mapping[str, Any],
    quantiles: Mapping[float, float],
    last_price: float,
    lot_size: int,
    holding: int,
) -> PolicyProposal | None:
    """The proposal this belief supports under `policy`, or None when it supports none."""
    horizon = int(belief["horizon"])
    if horizon not in policy.horizons or lot_size <= 0 or last_price <= 0:
        return None
    if belief.get("no_edge") or _blocking(list(belief.get("challenges", []))):
        return None
    if float(belief.get("total_weight", 0.0)) < policy.min_total_weight:
        return None
    probs: Mapping[str, float] = belief["probabilities"]

    if holding > 0 and probs["derate"] >= policy.min_derate_probability_to_exit:
        return _sized(policy, belief, quantiles, last_price, lot_size, "sell", holding, horizon)
    if holding == 0 and probs["rerate"] >= policy.min_rerate_probability:
        return _sized(policy, belief, quantiles, last_price, lot_size, "buy", None, horizon)
    return None


def _sized(
    policy: TradingPolicy,
    belief: Mapping[str, Any],
    quantiles: Mapping[float, float],
    last_price: float,
    lot_size: int,
    side: str,
    fixed_quantity: int | None,
    horizon: int,
) -> PolicyProposal | None:
    symbol = str(belief["symbol"])
    per_share_risk = last_price * (1.0 - math.exp(quantiles[0.1]))
    if fixed_quantity is not None:
        quantity = fixed_quantity
    else:
        if per_share_risk <= 0:
            return None
        raw = policy.risk_budget_per_trade / per_share_risk
        capped = min(raw, policy.max_notional_per_trade / last_price)
        quantity = int(math.floor(capped / lot_size)) * lot_size
        if quantity <= 0:
            return None
    notional = quantity * last_price
    rationale: dict[str, Any] = {
        "policy": policy.version,
        "belief_issue_date": str(belief["issue_date"]),
        "probabilities": dict(belief["probabilities"]),
        "top_evidence": list(belief.get("top_keys", [])),
        "challenges": list(belief.get("challenges", [])),
        "expected_range_80": [
            round(last_price * math.exp(quantiles[0.1]), 2),
            round(last_price * math.exp(quantiles[0.9]), 2),
        ],
        "per_share_risk_at_10pct": round(per_share_risk, 4),
    }
    return PolicyProposal(
        proposal_key=f"{symbol}|{side}|{horizon}",
        symbol=symbol,
        side=side,
        horizon=horizon,
        quantity=quantity,
        limit_price=round(last_price, 2),
        notional=round(notional, 2),
        rationale=rationale,
    )
