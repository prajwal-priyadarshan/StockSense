"""Per-channel conflation buffer (PHASE-02 §6.7.2): only the latest message per channel survives
between flushes, so a slow client falls behind gracefully — it misses intermediate states, never
queues them unboundedly (Phase 00 risk table: "UI flooding -> conflation + latest-state buffers").
"""

from __future__ import annotations

from typing import Any


class ConflationBuffer:
    def __init__(self) -> None:
        self._latest: dict[str, Any] = {}

    def update(self, channel: str, message: Any) -> None:
        self._latest[channel] = message

    def drain(self) -> dict[str, Any]:
        """Return and clear everything buffered since the last drain."""
        drained = self._latest
        self._latest = {}
        return drained

    def __len__(self) -> int:
        return len(self._latest)
