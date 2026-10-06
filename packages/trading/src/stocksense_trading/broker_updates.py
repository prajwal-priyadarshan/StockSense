"""Broker status updates arrive late, out of order, and more than once (PHASE-08 §9). Each update
carries a unique id, and an update is applied at most once. An update that would move an order
backwards in its state machine is recorded and ignored, so a stale message can never undo a fill."""

from __future__ import annotations

from dataclasses import dataclass, field

from stocksense_trading.state import TRANSITIONS, Event, State


@dataclass(frozen=True)
class BrokerUpdate:
    update_id: str
    client_order_id: str
    event: Event


@dataclass
class UpdateLedger:
    seen: set[str] = field(default_factory=set)
    states: dict[str, State] = field(default_factory=dict)
    ignored: list[tuple[str, str]] = field(default_factory=list)  # (update id, reason)

    def apply(self, update: BrokerUpdate) -> bool:
        """True when the update changed the order. Duplicates and stale updates return False."""
        if update.update_id in self.seen:
            self.ignored.append((update.update_id, "duplicate"))
            return False
        self.seen.add(update.update_id)
        current = self.states.get(update.client_order_id, State.APPROVED)
        target = TRANSITIONS.get((current, update.event))
        if target is None:
            self.ignored.append((update.update_id, f"{update.event.value} from {current.value}"))
            return False
        self.states[update.client_order_id] = target
        return True
