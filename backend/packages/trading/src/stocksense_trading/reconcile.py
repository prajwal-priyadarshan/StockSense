"""Reconciliation (PHASE-07 §6.5). The OMS's view of orders and positions is compared with what the
broker reports. A mismatch pauses trading until a person resolves it, because continuing on a
disagreement is how an account drifts from what the system believes it holds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Mismatch:
    kind: Literal["order_state", "order_quantity", "position", "missing_order", "unknown_order"]
    key: str
    oms: str
    broker: str


def reconcile(
    oms_orders: dict[str, tuple[str, int]],
    broker_orders: dict[str, tuple[str, int]],
    oms_positions: dict[str, int],
    broker_positions: dict[str, int],
) -> list[Mismatch]:
    """Each order is (state, filled quantity). An order the OMS has but the broker does not, or the
    reverse, is a mismatch, and so is any difference in state, quantity or position."""
    mismatches: list[Mismatch] = []
    for order_id in sorted(set(oms_orders) | set(broker_orders)):
        mine = oms_orders.get(order_id)
        theirs = broker_orders.get(order_id)
        if mine is None:
            mismatches.append(Mismatch("unknown_order", order_id, "absent", str(theirs)))
        elif theirs is None:
            mismatches.append(Mismatch("missing_order", order_id, str(mine), "absent"))
        else:
            if mine[0] != theirs[0]:
                mismatches.append(Mismatch("order_state", order_id, mine[0], theirs[0]))
            if mine[1] != theirs[1]:
                mismatches.append(
                    Mismatch("order_quantity", order_id, str(mine[1]), str(theirs[1]))
                )
    for symbol in sorted(set(oms_positions) | set(broker_positions)):
        mine_q = oms_positions.get(symbol, 0)
        theirs_q = broker_positions.get(symbol, 0)
        if mine_q != theirs_q:
            mismatches.append(Mismatch("position", symbol, str(mine_q), str(theirs_q)))
    return mismatches


def trading_allowed(mismatches: list[Mismatch]) -> bool:
    return not mismatches
