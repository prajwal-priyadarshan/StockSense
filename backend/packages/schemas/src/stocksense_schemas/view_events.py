"""`view.subscriptions` payload (PHASE-02 §6.7.4): drives the tick ingestor's dynamic
subscriptions — symbols currently being viewed join the desired subscription set (universe tier
∪ watchlist ∪ currently-viewed symbols, PHASE-02 §6.4.2).
"""

from __future__ import annotations

from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class ViewSubscriptionsPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "view.subscriptions"

    session_id: str
    symbols: list[str]
