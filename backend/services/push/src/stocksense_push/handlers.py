"""Push gateway connection handling: parses client protocol messages against a session, and
emits `view.subscriptions` so the tick ingestor subscribes to symbols users are viewing
(PHASE-02 §6.7.1, §6.7.4).
"""

from __future__ import annotations

from typing import Any, Protocol

from stocksense_clock import Clock

from stocksense_push.protocol import (
    PingMessage,
    ResyncRequiredMessage,
    SubscribeMessage,
    UnsubscribeMessage,
)
from stocksense_push.sessions import Session, SessionRegistry


class ViewSubscriptionPublisher(Protocol):
    async def publish_view(self, session_id: str, symbols: list[str]) -> None: ...


def symbols_from_channels(channels: list[str]) -> list[str]:
    """Extract the symbol from `live:{symbol}` channels — other channel kinds (`screener:*`,
    `alerts`, `orders`) don't drive tick-ingestor subscriptions."""
    return [c.split(":", 1)[1] for c in channels if c.startswith("live:") and ":" in c]


class PushConnectionHandler:
    def __init__(
        self,
        registry: SessionRegistry,
        view_publisher: ViewSubscriptionPublisher,
        clock: Clock,
    ) -> None:
        self._registry = registry
        self._view_publisher = view_publisher
        self._clock = clock

    async def handle_message(self, session: Session, raw: dict[str, Any]) -> None:
        message_type = raw.get("type")
        if message_type == "subscribe":
            subscribe = SubscribeMessage.model_validate(raw)
            self._registry.subscribe(session.session_id, subscribe.channels)
            if subscribe.last_seq is not None and session.sender is not None:
                # This is a fresh session (a new WebSocket connection, `seq` back at 0) - it can
                # never honestly claim continuity with a `last_seq` remembered from whatever
                # connection came before it, so tell the client to treat its state as stale.
                await session.sender.send_json(
                    ResyncRequiredMessage(
                        seq=session.next_seq(), ts=self._clock.now().isoformat()
                    ).model_dump()
                )
            await self._publish_view(session)
        elif message_type == "unsubscribe":
            unsubscribe = UnsubscribeMessage.model_validate(raw)
            self._registry.unsubscribe(session.session_id, unsubscribe.channels)
            await self._publish_view(session)
        elif message_type == "ping":
            PingMessage.model_validate(raw)
        # Unknown message types are ignored rather than closing the connection - a forward-
        # compatible client sending a newer message type shouldn't be disconnected for it.

    async def _publish_view(self, session: Session) -> None:
        symbols = symbols_from_channels(list(session.channels))
        await self._view_publisher.publish_view(session.session_id, symbols)
