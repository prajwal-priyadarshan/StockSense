"""The belief engine's event handling (E-01, E-03, E-04).

Evidence arrives, the affected symbol's beliefs are recomputed, and each changed belief is offered
to a per-(symbol, horizon) `BeliefPublisher`. The publisher is the flood guard (E-40): a thousand
evidence items for one symbol in a second produce at most one publication per floor interval, and
`flush_pending` makes sure the final state of a burst is still published once the floor passes,
so rate limiting delays an update and never loses it.

Outputs go through the `BeliefOutputs` port (ledger row, projection, hot copy, `belief.updated`),
so the logic here is tested without a database or a broker.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from typing import Protocol

from stocksense_agents.skeptic import Challenge
from stocksense_belief.publisher import BeliefPublisher
from stocksense_clock import IST, Clock
from stocksense_observability import get_logger
from stocksense_observability.metrics import counter, gauge, histogram

from stocksense_belief_engine.state import BeliefState, LiveBelief, LiveEvidence

logger = get_logger(__name__)

belief_updates_total = counter("belief_updates", "Beliefs published by the engine", ["trigger"])
belief_suppressed_total = counter(
    "belief_updates_suppressed", "Belief changes held back by the rate limiter"
)
no_edge_ratio = gauge("no_edge_ratio", "Share of the engine's current beliefs that have no edge")
event_to_belief_seconds = histogram(
    "event_to_belief_seconds", "Seconds from evidence receipt to its belief being published"
)


class BeliefOutputs(Protocol):
    async def write(self, belief: LiveBelief, computed_at: datetime) -> None:
        """Persist the live version, refresh the projection and the hot copy."""
        ...

    async def announce(self, belief: LiveBelief, computed_at: datetime) -> None:
        """Publish `belief.updated`."""
        ...

    async def write_challenge(
        self, symbol: str, challenge_id: str, challenge: Challenge, as_of: date, at: datetime
    ) -> None: ...

    async def sync_evidence(self, evidence: list[LiveEvidence]) -> None:
        """Make the active-evidence projection match what the engine holds."""
        ...


Reload = Callable[[], Awaitable[BeliefState | None]]


def challenge_id_for(symbol: str, check: str, keys: tuple[str, ...], as_of: date) -> str:
    text = f"{symbol}|{check}|{','.join(keys)}|{as_of.isoformat()}"
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class BeliefEngineService:
    def __init__(
        self,
        state: BeliefState,
        outputs: BeliefOutputs,
        clock: Clock,
        reload: Reload,
        *,
        floor_ms: int = 1_000,
        min_interval_ms: int = 5_000,
        materiality: float = 0.05,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.state = state
        self._outputs = outputs
        self._clock = clock
        self._reload = reload
        self._monotonic = monotonic
        self._publisher_args = (floor_ms, min_interval_ms, materiality)
        self._publishers: dict[tuple[str, int], BeliefPublisher] = {}
        self._pending: dict[tuple[str, int], LiveBelief] = {}
        self._received_at: dict[tuple[str, int], float] = {}
        self.rejected: dict[str, int] = {}

    # --- time ---
    def today(self) -> date:
        return self._clock.now().astimezone(IST).date()

    def _now_ms(self) -> int:
        return int(self._monotonic() * 1000)

    def _publisher(self, symbol: str, horizon: int) -> BeliefPublisher:
        key = (symbol, horizon)
        if key not in self._publishers:
            floor, interval, materiality = self._publisher_args
            self._publishers[key] = BeliefPublisher(
                min_interval_ms=interval, floor_ms=floor, materiality=materiality
            )
        return self._publishers[key]

    # --- events ---
    async def on_evidence(self, ev: LiveEvidence) -> bool:
        """Handle one `evidence.created`. True when it was accepted."""
        received = self._monotonic()
        reason = self.state.apply(ev, self.today())
        if reason is not None:
            self.rejected[reason] = self.rejected.get(reason, 0) + 1
            logger.warning(
                "evidence_rejected", extra={"evidence_id": ev.evidence_id, "reason": reason}
            )
            return False
        await self._recompute_symbol(ev.symbol, trigger="evidence", received=received)
        return True

    async def on_challenge(
        self, symbol: str, challenge_id: str, challenge: Challenge, raised_at: datetime
    ) -> None:
        self.state.add_challenge(symbol, challenge_id, challenge)
        await self._outputs.write_challenge(
            symbol, challenge_id, challenge, self.today(), raised_at
        )
        await self._recompute_symbol(symbol, trigger="challenge", received=self._monotonic())

    async def on_reliability_updated(self) -> bool:
        """A new fit landed: reload the configuration and evidence from the ledger and
        re-evaluate everything. Returns False (keeping the old state) if the reload fails."""
        try:
            fresh = await self._reload()
        except Exception:  # noqa: BLE001 - keep serving the old state rather than stop
            logger.exception("belief_reload_failed")
            return False
        if fresh is None:
            return False
        self.state = fresh
        await self.decay(trigger="reload")
        return True

    # --- output ---
    async def _recompute_symbol(self, symbol: str, *, trigger: str, received: float) -> None:
        for belief in self.state.beliefs_for(symbol, self.today()):
            self._received_at.setdefault((belief.symbol, belief.horizon), received)
            await self._offer(belief, trigger)

    async def _offer(self, belief: LiveBelief, trigger: str) -> None:
        key = (belief.symbol, belief.horizon)
        if self._publisher(*key).offer(self._now_ms(), belief.result.probabilities):
            self._pending.pop(key, None)
            await self._emit(belief, trigger)
        else:
            self._pending[key] = belief
            belief_suppressed_total.inc()

    async def _emit(self, belief: LiveBelief, trigger: str) -> None:
        computed_at = self._clock.now()
        await self._outputs.write(belief, computed_at)
        await self._outputs.announce(belief, computed_at)
        belief_updates_total.labels(trigger=trigger).inc()
        started = self._received_at.pop((belief.symbol, belief.horizon), None)
        if started is not None:
            event_to_belief_seconds.observe(max(0.0, self._monotonic() - started))

    async def flush_pending(self) -> int:
        """Publish held-back beliefs whose floor has passed. Call about once a second."""
        published = 0
        for key, belief in sorted(self._pending.items()):
            publisher = self._publisher(*key)
            if publisher.offer(self._now_ms(), belief.result.probabilities):
                del self._pending[key]
                await self._emit(belief, "flush")
                published += 1
        return published

    async def decay(self, *, trigger: str = "decay") -> int:
        """The decay tick: re-evaluate every belief with no new evidence. Returns how many were
        offered. Beliefs that did not move materially are not republished, by the publisher."""
        offered = 0
        for belief in self.state.decay_tick(self.today()):
            await self._offer(belief, trigger)
            offered += 1
        await self._outputs.sync_evidence(self.state.all_evidence())
        self._update_no_edge_ratio()
        return offered

    def _update_no_edge_ratio(self) -> None:
        beliefs = [b for s in self.state.symbols for b in self.state.beliefs_for(s, self.today())]
        if beliefs:
            no_edge_ratio.set(sum(1 for b in beliefs if b.no_edge) / len(beliefs))
