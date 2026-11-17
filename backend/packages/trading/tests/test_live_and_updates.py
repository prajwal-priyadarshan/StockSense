from typing import Any

import pytest
from stocksense_trading.broker_updates import BrokerUpdate, UpdateLedger
from stocksense_trading.live import AmbiguousFailure, LiveBroker, LiveGuards, broker_tag
from stocksense_trading.state import Event, State

PARAMS: dict[str, Any] = {"exchange": "NSE", "tradingsymbol": "INFY", "transaction_type": "BUY"}


class _FakeKite:
    """A broker that remembers every order and can lose the reply to a placement."""

    def __init__(self, lose_reply_on: set[int] | None = None) -> None:
        self.orders_placed: list[dict[str, Any]] = []
        self._lose_reply_on = lose_reply_on or set()
        self._calls = 0

    def place_order(self, **params: Any) -> str:
        self._calls += 1
        order_id = f"B{len(self.orders_placed) + 1:04d}"
        self.orders_placed.append({"order_id": order_id, "tag": params["tag"]})
        if self._calls in self._lose_reply_on:
            raise AmbiguousFailure("connection reset after the broker accepted the order")
        return order_id

    def orders(self) -> list[dict[str, Any]]:
        return list(self.orders_placed)

    def cancel_order(self, order_id: str) -> str:
        return order_id


# --- guards ---


def _guards(**overrides: Any) -> LiveGuards:
    base: dict[str, Any] = {
        "live_enabled": True,
        "algo_id_registered": True,
        "static_ip_whitelisted": True,
        "checklist_ready": True,
        "kill_switch_active": False,
        "max_order_value": 10_000.0,
        "configured_order_value": 5_000.0,
    }
    base.update(overrides)
    return LiveGuards(**base)


def test_live_trading_is_refused_by_default_and_names_every_failed_guard() -> None:
    guards = _guards(live_enabled=False, algo_id_registered=False, kill_switch_active=True)
    assert not guards.allowed()
    text = " | ".join(guards.failures())
    assert "disabled" in text and "algo identification" in text and "kill switch" in text


def test_every_guard_must_hold_before_live_is_allowed() -> None:
    assert _guards().allowed()
    assert not _guards(static_ip_whitelisted=False).allowed()
    assert not _guards(checklist_ready=False).allowed()
    assert not _guards(configured_order_value=20_000.0).allowed()


# --- idempotent submission ---


def test_a_lost_reply_never_produces_a_second_order() -> None:
    kite = _FakeKite(lose_reply_on={1})  # the broker accepts the first call but the reply is lost
    broker = LiveBroker(kite)
    # The first attempt fails ambiguously; the adapter finds the order by its tag and returns it.
    order_id = broker.place(client_order_id="so-abc", params=PARAMS)
    assert order_id == "B0001"
    assert len(kite.orders_placed) == 1


def test_a_failure_before_the_broker_saw_the_order_can_be_retried_safely() -> None:
    class _NeverReached(_FakeKite):
        def place_order(self, **params: Any) -> str:
            raise AmbiguousFailure("no route to host")

    broker = LiveBroker(_NeverReached())
    with pytest.raises(AmbiguousFailure):
        broker.place(client_order_id="so-xyz", params=PARAMS)


def test_a_repeated_placement_returns_the_same_broker_order() -> None:
    kite = _FakeKite()
    broker = LiveBroker(kite)
    first = broker.place(client_order_id="so-1", params=PARAMS)
    second = broker.place(client_order_id="so-1", params=PARAMS)
    assert first == second and len(kite.orders_placed) == 1


def test_broker_tags_are_within_the_length_limit_and_stable() -> None:
    tag = broker_tag("so-anything-at-all")
    assert len(tag) <= 20 and tag == broker_tag("so-anything-at-all")


# --- duplicate and out-of-order broker updates ---


def _update(uid: str, event: Event, order: str = "so-1") -> BrokerUpdate:
    return BrokerUpdate(update_id=uid, client_order_id=order, event=event)


def test_a_duplicate_update_is_applied_once() -> None:
    ledger = UpdateLedger()
    assert ledger.apply(_update("u1", Event.BROKER_ACCEPTED))
    assert not ledger.apply(_update("u1", Event.BROKER_ACCEPTED))
    assert ledger.states["so-1"] is State.SUBMITTED
    assert ledger.ignored == [("u1", "duplicate")]


def test_a_late_partial_fill_cannot_undo_a_full_fill() -> None:
    ledger = UpdateLedger()
    ledger.apply(_update("a", Event.BROKER_ACCEPTED))
    ledger.apply(_update("c", Event.FULL_FILL))
    stale = ledger.apply(_update("b", Event.PARTIAL_FILL))  # arrives after the full fill
    assert not stale
    assert ledger.states["so-1"] is State.FILLED


def test_updates_applied_in_any_order_that_is_legal_reach_the_same_state() -> None:
    legal = [
        _update("1", Event.BROKER_ACCEPTED),
        _update("2", Event.PARTIAL_FILL),
        _update("3", Event.FULL_FILL),
    ]
    forward = UpdateLedger()
    for update in legal:
        forward.apply(update)
    # Duplicates interleaved with the same messages change nothing.
    noisy = UpdateLedger()
    for update in [legal[0], legal[0], legal[1], legal[2], legal[1], legal[2]]:
        noisy.apply(update)
    assert forward.states == noisy.states == {"so-1": State.FILLED}
