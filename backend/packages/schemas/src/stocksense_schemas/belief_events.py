"""Belief-layer payloads (TRD §6.2, REMAINING-WORK E-02, L-01).

* `evidence.created`: one piece of evidence the belief engine may use. It carries a typed key and
  strength, never a probability; the likelihood ratio is looked up from the fitted table.
* `challenge.raised`: the Skeptic's objection to a symbol's belief, with its effect.
* `reliability.updated`: new per-source weights and tempering, fitted from resolved beliefs.
* `belief.updated`: the engine's current belief for one symbol and horizon.

Class S (shared market-wide) events: no `tenant_id` anywhere in this module, by design.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class EvidenceCreatedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "evidence.created"

    evidence_id: str  # deterministic, so a redelivered or rebuilt event is the same event
    symbol: str
    evidence_key: str  # "<type>:<strength>", the key likelihood ratios are looked up by
    evidence_type: str
    strength: str  # "weak" or "strong"
    source: str  # "technical", "quant", "event", ...
    cluster_id: str  # items about the same story share one, so they are not double counted
    valid_date: date  # the session the event happened on
    half_life_sessions: float


@register_payload
class ChallengeRaisedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "challenge.raised"

    challenge_id: str
    symbol: str
    check: str  # e.g. "staleness", "concentration", "thin_sample"
    action: str  # "downweight", "widen" or "block"
    target_keys: list[str]
    factor: float | None = None
    rationale: str = ""


@register_payload
class ReliabilityUpdatedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "reliability.updated"

    as_of: date
    weights: dict[str, float]  # "<source>:<horizon>" -> weight
    tau: dict[str, float]  # "<horizon>" -> tempering
    lr_table_version: str


@register_payload
class BeliefUpdatedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "belief.updated"

    symbol: str
    horizon: int
    as_of: date
    probabilities: dict[str, float]  # rerate / range / derate
    total_weight: float
    top_keys: list[list[str | float]]
    no_edge: bool
    no_edge_reasons: list[str]
    lr_table_version: str
    tau: float
    version: str  # digest of the exact inputs; the same inputs always give the same version
    computed_at: datetime
    challenge_checks: list[str] = []  # names of the Skeptic checks that fired, e.g. "conflict"


@register_payload
class ScreenerUpdatedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "screener.updated"

    list_name: str  # one of the five ranked lists
    horizon: int
    items: list[str]  # symbols, best first
    computed_at: datetime


@register_payload
class AlertTriggeredPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "alert.triggered"
    TENANT_SCOPED: ClassVar[bool] = True

    alert_id: str
    rule_id: str
    subject: str  # the symbol
    severity: str
    value: float
    fired_at: datetime
    causes: list[str] = []  # ids of the belief versions or evidence that caused it
    # Class T: an alert belongs to one workspace, so the event names it. Consumers refuse an
    # alert without one (L-02).
    tenant_id: str
