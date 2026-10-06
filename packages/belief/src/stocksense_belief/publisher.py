"""Rate-limited publishing of belief updates (PHASE-04 §6.4.6, ARCHITECTURE §6.4).

A belief is published at most once per `floor_ms`, whatever changes. Between the floor and
`min_interval_ms` it is published only when a scenario moved by at least `materiality`. After
`min_interval_ms` it is published regardless. The floor is what stops a burst of evidence from
flooding the bus.
"""

from __future__ import annotations

from collections.abc import Mapping

from stocksense_domain import Scenario


class BeliefPublisher:
    def __init__(
        self,
        *,
        min_interval_ms: int = 5_000,
        floor_ms: int = 1_000,
        materiality: float = 0.05,
    ) -> None:
        if floor_ms > min_interval_ms:
            raise ValueError("floor_ms cannot exceed min_interval_ms")
        self._min_interval_ms = min_interval_ms
        self._floor_ms = floor_ms
        self._materiality = materiality
        self._last_ms: int | None = None
        self._last_probs: Mapping[Scenario, float] | None = None

    def offer(self, now_ms: int, probabilities: Mapping[Scenario, float]) -> bool:
        """True when this belief should be published now."""
        if self._last_ms is None or self._last_probs is None:
            return self._publish(now_ms, probabilities)
        elapsed = now_ms - self._last_ms
        if elapsed < self._floor_ms:
            return False
        moved = max(abs(probabilities[s] - self._last_probs[s]) for s in Scenario)
        if elapsed >= self._min_interval_ms or moved >= self._materiality:
            return self._publish(now_ms, probabilities)
        return False

    def _publish(self, now_ms: int, probabilities: Mapping[Scenario, float]) -> bool:
        self._last_ms = now_ms
        self._last_probs = dict(probabilities)
        return True
