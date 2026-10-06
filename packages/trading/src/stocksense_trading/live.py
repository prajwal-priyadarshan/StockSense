"""Live broker adapter and its guards (PHASE-08 §6, Gate A). This is built and tested against a fake
client, but it is not wired into the submission path: the workflows still send every order to the
simulated broker. Connecting it is a deliberate later step, and the guards below refuse to start it
unless the owner has recorded that the regulatory prerequisites are verified.

The adapter's central promise is that a network failure after an order was accepted never causes a
second order. Each order carries a tag derived from its client order id. After any ambiguous failure
the adapter looks the tag up at the broker before it sends again, so a retry can only find or create
the order once.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


class KiteLike(Protocol):
    """The broker SDK surface the adapter uses. The real client matches it; tests pass a fake."""

    def place_order(self, **params: Any) -> str: ...
    def orders(self) -> list[dict[str, Any]]: ...
    def cancel_order(self, order_id: str) -> str: ...


class AmbiguousFailure(RuntimeError):
    """The request may or may not have reached the broker (a timeout or a dropped connection)."""


@dataclass(frozen=True)
class LiveGuards:
    """Everything that must hold before live submission is allowed. Each failure is a reason."""

    live_enabled: bool
    algo_id_registered: bool  # the broker-side algo identification the SEBI framework requires
    static_ip_whitelisted: bool  # order placement is validated against a whitelisted IP
    checklist_ready: bool  # the pre-session checklist reported ready today
    kill_switch_active: bool
    max_order_value: float
    configured_order_value: float

    def failures(self) -> list[str]:
        out: list[str] = []
        if not self.live_enabled:
            out.append("live trading is disabled in configuration")
        if not self.algo_id_registered:
            out.append("the algo identification is not recorded as registered")
        if not self.static_ip_whitelisted:
            out.append("the static IP whitelisting is not recorded as verified")
        if not self.checklist_ready:
            out.append("the pre-session checklist is not ready")
        if self.kill_switch_active:
            out.append("the kill switch is active")
        if self.configured_order_value > self.max_order_value:
            out.append(
                f"live order value limit {self.max_order_value:,.0f} is below the configured "
                f"{self.configured_order_value:,.0f}"
            )
        return out

    def allowed(self) -> bool:
        return not self.failures()


def broker_tag(client_order_id: str) -> str:
    """A broker tag of at most 20 characters, derived from the client order id."""
    return hashlib.sha256(client_order_id.encode()).hexdigest()[:20]


@dataclass
class LiveBroker:
    client: KiteLike
    submitted: dict[str, str] = field(default_factory=dict)  # client_order_id -> broker order id

    def place(self, *, client_order_id: str, params: Mapping[str, Any]) -> str:
        """Place an order exactly once. Returns the broker order id."""
        if client_order_id in self.submitted:
            return self.submitted[client_order_id]
        tag = broker_tag(client_order_id)
        try:
            order_id = self.client.place_order(tag=tag, **params)
        except AmbiguousFailure:
            # The order may already exist. Look for it by tag before anything else.
            existing = self._find_by_tag(tag)
            if existing is None:
                raise  # nothing reached the broker; the caller may retry safely
            order_id = existing
        self.submitted[client_order_id] = order_id
        return order_id

    def _find_by_tag(self, tag: str) -> str | None:
        for order in self.client.orders():
            if order.get("tag") == tag:
                return str(order["order_id"])
        return None
