"""The order management system (TRD §13, PHASE-07 §6.4). Orders move only through the state table.
Submission is refused unless the order is approved and the kill switch is off. Client order ids
come from the proposal id, so retrying a submission cannot place a second order."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from stocksense_observability.metrics import counter

from stocksense_trading.killswitch import KillSwitch
from stocksense_trading.simbroker import Market, SimBroker
from stocksense_trading.state import Event, InvalidTransition, State, transition


@dataclass
class Order:
    client_order_id: str
    proposal_id: str
    symbol: str
    side: str
    quantity: int
    limit_price: float | None
    state: State = State.PROPOSED
    filled_quantity: int = 0
    average_price: float | None = None
    transitions: list[tuple[str, str, str]] = field(default_factory=list)


orders_total = counter("orders", "Order state transitions, by the state entered", ["state"])


def client_order_id_for(proposal_id: str) -> str:
    return "so-" + hashlib.sha256(proposal_id.encode()).hexdigest()[:24]


class OrderBook:
    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def get(self, client_order_id: str) -> Order | None:
        return self._orders.get(client_order_id)

    def orders(self) -> list[Order]:
        return list(self._orders.values())

    def create(
        self,
        *,
        proposal_id: str,
        symbol: str,
        side: str,
        quantity: int,
        limit_price: float | None,
    ) -> Order:
        """Create an order for a proposal. Creating the same proposal again returns the existing
        order, so the call is idempotent."""
        client_id = client_order_id_for(proposal_id)
        existing = self._orders.get(client_id)
        if existing is not None:
            return existing
        order = Order(client_id, proposal_id, symbol, side, quantity, limit_price)
        self._orders[client_id] = order
        return order

    def apply(self, client_order_id: str, event: Event) -> Order:
        order = self._require(client_order_id)
        new_state = transition(order.state, event)
        order.transitions.append((order.state.value, event.value, new_state.value))
        orders_total.labels(state=new_state.value).inc()
        order.state = new_state
        return order

    def submit(
        self,
        client_order_id: str,
        *,
        kill_switch: KillSwitch,
        broker: SimBroker,
        market: Market,
    ) -> Order:
        """Send an approved order to the broker. Refused when the kill switch is on, which cancels
        the order instead, and refused for anything not yet approved."""
        order = self._require(client_order_id)
        if kill_switch.blocks_submission():
            return self.apply(client_order_id, Event.KILL_SWITCH)
        if order.state is not State.APPROVED:
            raise InvalidTransition(
                f"an order must be approved before submission; this one is {order.state.value}"
            )
        self.apply(client_order_id, Event.BROKER_ACCEPTED)
        response = broker.place_order(
            side=order.side,  # type: ignore[arg-type]
            quantity=order.quantity,
            limit_price=order.limit_price,
            market=market,
        )
        if response.status == "rejected":
            return self.apply(client_order_id, Event.BROKER_REJECTED)
        if response.average_price is not None:
            order.filled_quantity = response.filled_quantity
            order.average_price = response.average_price
        if response.status == "filled":
            return self.apply(client_order_id, Event.FULL_FILL)
        if response.status == "partially_filled":
            return self.apply(client_order_id, Event.PARTIAL_FILL)
        return order  # open: a limit that has not crossed yet stays submitted

    def cancel_open(self, kill_switch: KillSwitch) -> list[Order]:
        """Kill switch: cancel every order that is not yet filled or terminal."""
        cancelled: list[Order] = []
        if not kill_switch.blocks_submission():
            return cancelled
        for order in self._orders.values():
            if order.state is State.APPROVED:
                cancelled.append(self.apply(order.client_order_id, Event.KILL_SWITCH))
            elif order.state in (State.SUBMITTED, State.PARTIALLY_FILLED):
                cancelled.append(self.apply(order.client_order_id, Event.CANCEL_CONFIRMED))
        return cancelled

    def _require(self, client_order_id: str) -> Order:
        order = self._orders.get(client_order_id)
        if order is None:
            raise KeyError(f"unknown order {client_order_id}")
        return order
