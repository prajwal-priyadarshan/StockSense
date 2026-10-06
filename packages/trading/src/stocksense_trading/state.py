"""The order and proposal state machine (TRD §13). Every transition is an explicit table entry, so
an order cannot reach `submitted` unless it went through `approved`. The table is the only way
state changes, and an illegal event raises instead of being ignored."""

from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    PROPOSED = "proposed"
    RISK_CHECKED = "risk_checked"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    SUBMITTED = "submitted"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    BROKER_REJECTED = "broker_rejected"
    CANCELLED = "cancelled"
    RECONCILED = "reconciled"


class Event(StrEnum):
    CREATED = "created"
    RISK_PASSED = "risk_passed"
    RISK_FAILED = "risk_failed"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVE = "approve"
    REJECT = "reject"
    TIMEOUT = "timeout"
    KILL_SWITCH = "kill_switch"
    BROKER_ACCEPTED = "broker_accepted"
    BROKER_REJECTED = "broker_rejected"
    PARTIAL_FILL = "partial_fill"
    FULL_FILL = "full_fill"
    CANCEL_CONFIRMED = "cancel_confirmed"
    RECONCILED = "reconciled"


class InvalidTransition(ValueError):
    """Raised for any event the current state does not allow."""


TRANSITIONS: dict[tuple[State, Event], State] = {
    (State.PROPOSED, Event.RISK_PASSED): State.RISK_CHECKED,
    (State.PROPOSED, Event.RISK_FAILED): State.REJECTED,
    (State.RISK_CHECKED, Event.APPROVAL_REQUESTED): State.AWAITING_APPROVAL,
    (State.AWAITING_APPROVAL, Event.APPROVE): State.APPROVED,
    (State.AWAITING_APPROVAL, Event.REJECT): State.REJECTED,
    (State.AWAITING_APPROVAL, Event.TIMEOUT): State.EXPIRED,
    (State.APPROVED, Event.KILL_SWITCH): State.CANCELLED,
    (State.APPROVED, Event.BROKER_ACCEPTED): State.SUBMITTED,
    (State.SUBMITTED, Event.PARTIAL_FILL): State.PARTIALLY_FILLED,
    (State.SUBMITTED, Event.FULL_FILL): State.FILLED,
    (State.SUBMITTED, Event.BROKER_REJECTED): State.BROKER_REJECTED,
    (State.SUBMITTED, Event.CANCEL_CONFIRMED): State.CANCELLED,
    (State.PARTIALLY_FILLED, Event.PARTIAL_FILL): State.PARTIALLY_FILLED,
    (State.PARTIALLY_FILLED, Event.FULL_FILL): State.FILLED,
    (State.PARTIALLY_FILLED, Event.CANCEL_CONFIRMED): State.CANCELLED,
    (State.FILLED, Event.RECONCILED): State.RECONCILED,
}

TERMINAL: frozenset[State] = frozenset(
    {
        State.REJECTED,
        State.EXPIRED,
        State.BROKER_REJECTED,
        State.CANCELLED,
        State.RECONCILED,
    }
)


def transition(state: State, event: Event) -> State:
    try:
        return TRANSITIONS[(state, event)]
    except KeyError as exc:
        raise InvalidTransition(f"{event.value!r} is not allowed from {state.value!r}") from exc


def allowed_events(state: State) -> frozenset[Event]:
    return frozenset(event for (from_state, event) in TRANSITIONS if from_state is state)
