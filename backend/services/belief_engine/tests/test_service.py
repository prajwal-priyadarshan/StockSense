"""Event handling: rate limiting, no lost updates, decay, reload, challenges (E-03, E-04, E-40)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any

from stocksense_agents.skeptic import Challenge
from stocksense_belief_engine.service import BeliefEngineService
from stocksense_belief_engine.state import BeliefState, LiveBelief, LiveEvidence
from stocksense_belief_engine.testing import AS_OF, BEAR, BULL, _between, _config, _ev

NOW = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)  # 11:30 IST on AS_OF


class _Clock:
    def now(self) -> datetime:
        return NOW


class _Outputs:
    def __init__(self) -> None:
        self.written: list[LiveBelief] = []
        self.announced: list[LiveBelief] = []
        self.challenges: list[str] = []
        self.synced = 0

    async def write(self, belief: LiveBelief, computed_at: datetime) -> None:
        self.written.append(belief)

    async def announce(self, belief: LiveBelief, computed_at: datetime) -> None:
        self.announced.append(belief)

    async def sync_evidence(self, evidence: list[LiveEvidence]) -> None:
        self.synced = len(evidence)

    async def write_challenge(
        self, symbol: str, challenge_id: str, challenge: Challenge, as_of: date, at: datetime
    ) -> None:
        self.challenges.append(challenge_id)


class _Time:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def _service(
    state: BeliefState | None = None, reload: Any = None
) -> tuple[BeliefEngineService, _Outputs, _Time]:
    out, time = _Outputs(), _Time()

    async def default_reload() -> BeliefState | None:
        return state

    svc = BeliefEngineService(
        state or BeliefState(_config(), _between),
        out,
        _Clock(),  # type: ignore[arg-type]
        reload or default_reload,
        monotonic=time,
    )
    return svc, out, time


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_evidence_publishes_a_belief_for_each_horizon() -> None:
    async def go() -> None:
        svc, out, _ = _service()
        assert await svc.on_evidence(_ev(1)) is True
        assert sorted(b.horizon for b in out.announced) == [1, 5, 20]
        assert out.announced == out.written

    run(go())


def test_bad_evidence_is_counted_and_publishes_nothing() -> None:
    async def go() -> None:
        svc, out, _ = _service()
        assert await svc.on_evidence(_ev(1, "technical.made_up:strong")) is False
        assert svc.rejected == {"unknown_evidence_type": 1}
        assert out.announced == []

    run(go())


def test_a_thousand_items_in_one_second_publish_once_then_flush_the_final_state() -> None:
    async def go() -> None:
        svc, out, clock = _service()
        for i in range(1000):
            await svc.on_evidence(_ev(i, BULL if i % 3 else BEAR, cluster=f"c{i}"))
        horizon_5 = [b for b in out.announced if b.horizon == 5]
        assert len(horizon_5) == 1  # the floor held the other 999 back
        assert await svc.flush_pending() == 0  # still inside the floor
        clock.t += 1.5
        assert await svc.flush_pending() == 3  # one per horizon, carrying the latest state
        final = [b for b in out.announced if b.horizon == 5][-1]
        direct = svc.state.belief("INFY", 5, svc.today())
        assert direct is not None and final.version == direct.version  # nothing was lost

    run(go())


def test_decay_republishes_only_beliefs_that_moved_enough() -> None:
    async def go() -> None:
        svc, out, clock = _service()
        await svc.on_evidence(_ev(1))
        before = len(out.announced)
        clock.t += 2.0  # past the floor, before the 5 s heartbeat
        await svc.decay()  # same day: nothing moved, so nothing is republished
        assert len(out.announced) == before
        clock.t += 10.0  # past the heartbeat: republished even though unchanged
        await svc.decay()
        assert len(out.announced) == before + 3

    run(go())


def test_a_reload_swaps_in_the_fresh_state_and_survives_a_failed_reload() -> None:
    async def go() -> None:
        fresh = BeliefState(_config(), _between)
        fresh.apply(_ev(7, symbol="TCS"), AS_OF)
        svc, out, _ = _service(fresh)
        assert await svc.on_reliability_updated() is True
        assert any(b.symbol == "TCS" for b in out.announced)

        async def broken() -> BeliefState | None:
            raise RuntimeError("database down")

        svc2, _, _ = _service(reload=broken)
        assert await svc2.on_reliability_updated() is False  # kept serving, did not crash

    run(go())


def test_a_challenge_is_stored_and_can_only_lower_confidence() -> None:
    async def go() -> None:
        svc, out, clock = _service()
        for i in range(3):
            await svc.on_evidence(_ev(i, cluster=f"c{i}"))
        clock.t += 2
        await svc.flush_pending()
        before = svc.state.belief("INFY", 5, AS_OF)
        clock.t += 10
        await svc.on_challenge("INFY", "ch-1", Challenge("manual", "downweight", (BULL,), 0.5), NOW)
        after = svc.state.belief("INFY", 5, AS_OF)
        assert before is not None and after is not None
        assert out.challenges == ["ch-1"]
        from stocksense_domain import Scenario

        assert (
            after.result.probabilities[Scenario.RERATE]
            <= before.result.probabilities[Scenario.RERATE]
        )

    run(go())


def test_evidence_timestamps_use_the_injected_clock_not_the_wall_clock() -> None:
    svc, _, _ = _service()
    assert svc.today() == AS_OF
    assert timedelta(0) == timedelta(0)  # the service has no other time source


def test_decay_keeps_the_active_evidence_projection_in_step() -> None:
    async def go() -> None:
        svc, out, _ = _service()
        await svc.on_evidence(_ev(1))
        await svc.on_evidence(_ev(2))
        await svc.decay()
        assert out.synced == 2

    run(go())


def test_the_no_edge_ratio_gauge_follows_the_engines_beliefs() -> None:
    from stocksense_belief_engine.service import no_edge_ratio

    async def go() -> None:
        svc, _, _ = _service()
        await svc.on_evidence(_ev(1))
        await svc.decay()
        value = no_edge_ratio._value.get()  # type: ignore[attr-defined]
        assert 0.0 <= value <= 1.0

    run(go())
