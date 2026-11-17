"""The engine's real SQL against a migrated database (migration 0027): live versions are stored,
shown as the latest belief, and kept out of the reliability and tempering fit."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from stocksense_belief_engine.outputs import LedgerOutputs
from stocksense_belief_engine.state import BeliefState, LiveBelief
from stocksense_belief_engine.testing import AS_OF, _between, _config, _ev
from stocksense_data_access import PostgresPool
from stocksense_data_access.belief_repo import BeliefRepository, BeliefRow, EvidenceRow

from tests.integration.conftest import _with_pool

NOW = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)


class _Hot:
    def __init__(self) -> None:
        self.saved: dict[tuple[str, int], dict[str, Any]] = {}

    async def set_belief(self, symbol: str, horizon: int, belief: dict[str, Any]) -> None:
        self.saved[(symbol, horizon)] = belief


class _Producer:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []

    async def publish(self, topic: str, payload: Any, *, symbol: str | None = None) -> None:
        self.published.append((topic, payload.EVENT_TYPE))


def _belief() -> LiveBelief:
    state = BeliefState(_config(), _between)
    for i in range(3):
        state.apply(_ev(i, cluster=f"c{i}"), AS_OF)
    belief = state.belief("INFY", 5, AS_OF)
    assert belief is not None
    return belief


def test_a_live_belief_is_stored_projected_and_announced(scratch_dsn: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo, hot, producer = BeliefRepository(pool), _Hot(), _Producer()
        outputs = LedgerOutputs(repo, hot, producer)  # type: ignore[arg-type]
        belief = _belief()
        await outputs.write(belief, NOW)
        await outputs.announce(belief, NOW)
        await outputs.write(belief, NOW)  # the same version again is a no-op, not a duplicate

        async with pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT live, version FROM ledger.belief_versions WHERE symbol = 'INFY'"
            )
            proj = await conn.fetchrow(
                "SELECT version, no_edge FROM projection.belief_state_current "
                "WHERE symbol = 'INFY' AND horizon = 5"
            )
        assert [(r["live"], r["version"]) for r in rows] == [(True, belief.version)]
        assert proj is not None and proj["version"] == belief.version
        assert ("belief.updated", "belief.updated") in producer.published
        assert hot.saved[("INFY", 5)]["probabilities"] == belief.probabilities

        latest = await repo.latest_beliefs("INFY")
        assert latest[0]["probabilities"] == belief.probabilities

    _with_pool(scratch_dsn, go)


def test_live_versions_never_feed_the_reliability_fit(scratch_dsn: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = BeliefRepository(pool)
        outputs = LedgerOutputs(repo, _Hot(), _Producer())  # type: ignore[arg-type]
        await outputs.write(_belief(), NOW)
        async with pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ledger.forecasts (forecast_id, symbol, model, horizon, origin, "
                "issue_date, maturity_date, issue_close, quantiles, baseline_quantiles, "
                "scenario_probs, sigma_h, issued_known_time, status, realised_return, "
                "realised_scenario) SELECT forecast_id, 'INFY', 'belief_v1', 5, 'live', "
                "issue_date, issue_date, 100, '{}', '{}', '{}', 0.1, now(), 'resolved', 0.0, "
                "'range' FROM ledger.belief_versions WHERE symbol = 'INFY' LIMIT 1"
            )
        assert await repo.resolved_beliefs(date(2030, 1, 1)) == []  # the live row is excluded

    _with_pool(scratch_dsn, go)


def test_evidence_and_challenges_round_trip(scratch_dsn: str) -> None:
    async def go(pool: PostgresPool) -> None:
        repo = BeliefRepository(pool)
        row = EvidenceRow(
            "ev-x", "TCS", "technical.breakout_20d:strong", "technical.breakout_20d", "strong",
            "technical", "c", AS_OF, NOW, 3.0,
        )  # fmt: skip
        await repo.insert_evidence([row])
        assert [r.evidence_id for r in await repo.evidence_since(AS_OF)] == ["ev-x"]
        await repo.replace_active_evidence([row])
        await repo.insert_challenges(
            [
                {
                    "challenge_id": "ch", "symbol": "TCS", "as_of": AS_OF, "check_name": "manual",
                    "action": "block", "target_keys": [], "raised_at": NOW,
                }
            ]
        )  # fmt: skip
        async with pool.connection() as conn:
            assert await conn.fetchval("SELECT count(*) FROM ledger.challenges") == 1
            assert await conn.fetchval("SELECT count(*) FROM projection.evidence_active") == 1

    _with_pool(scratch_dsn, go)


_ = BeliefRow
