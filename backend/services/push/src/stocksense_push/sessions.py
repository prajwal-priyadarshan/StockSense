"""WebSocket session registry: per-connection channel subscriptions and monotonic sequence
numbers (PHASE-02 §6.7.1, TRD §7.3).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from stocksense_push.conflation import ConflationBuffer


class Sender(Protocol):
    """What a session needs to actually deliver a message — satisfied structurally by
    `fastapi.WebSocket` (duck-typed so this module never has to import a transport library)."""

    async def send_json(self, data: Any) -> None: ...


@dataclass
class Session:
    session_id: str
    channels: set[str] = field(default_factory=set)
    seq: int = 0
    sender: Sender | None = None
    conflation: ConflationBuffer = field(default_factory=ConflationBuffer)

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq


class SessionRegistry:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, session_id: str) -> Session:
        session = Session(session_id=session_id)
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def all_sessions(self) -> list[Session]:
        return list(self._sessions.values())

    def remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def subscribe(self, session_id: str, channels: list[str]) -> None:
        self._sessions[session_id].channels.update(channels)

    def unsubscribe(self, session_id: str, channels: list[str]) -> None:
        self._sessions[session_id].channels.difference_update(channels)

    def sessions_subscribed_to(self, channel: str) -> list[Session]:
        """Every session whose subscriptions cover `channel`, including via a wildcard like
        `screener:*` (TRD §7.3)."""
        return [s for s in self._sessions.values() if self._covers(s.channels, channel)]

    @staticmethod
    def _covers(subscribed: set[str], channel: str) -> bool:
        if channel in subscribed:
            return True
        return any(
            pattern.endswith("*") and channel.startswith(pattern[:-1]) for pattern in subscribed
        )
