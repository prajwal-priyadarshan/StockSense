"""Shared fixtures for the engine's tests: a small likelihood-ratio table, a config and evidence."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from stocksense_belief.lr import LRTable
from stocksense_clock import sessions_between
from stocksense_domain import Scenario

from stocksense_belief_engine.state import BeliefState, EngineConfig, LiveEvidence

AS_OF = date(2026, 11, 17)  # a Tuesday
BULL = "technical.breakout_20d:strong"
BEAR = "technical.breakdown_20d:strong"
NEUTRAL = "technical.gap_up:weak"


def _lr() -> LRTable:
    base = {Scenario.RERATE: 0.3, Scenario.RANGE: 0.4, Scenario.DERATE: 0.3}
    bull = {Scenario.RERATE: 1.6, Scenario.RANGE: 0.9, Scenario.DERATE: 0.6}
    bear = {Scenario.RERATE: 0.6, Scenario.RANGE: 0.9, Scenario.DERATE: 1.6}
    flat = {s: 1.0 for s in Scenario}
    return LRTable(
        version="lr-test",
        fitted_through=date(2026, 11, 1),
        base_rates={h: base for h in (1, 5, 20)},
        base_n={1: 1000, 5: 1000, 20: 1000},
        lr={
            (k, h): r for k, r in ((BULL, bull), (BEAR, bear), (NEUTRAL, flat)) for h in (1, 5, 20)
        },
        n_obs={(k, h): 500 for k in (BULL, BEAR, NEUTRAL) for h in (1, 5, 20)},
    )


def _config(**overrides: object) -> EngineConfig:
    values: dict[str, object] = {
        "lr": _lr(),
        "reliability": {("technical", h): 1.0 for h in (1, 5, 20)},
        "tau": {1: 1.0, 5: 1.0, 20: 1.0},
        "known_sources": frozenset({"technical", "quant"}),
    }
    values.update(overrides)
    return EngineConfig(**values)  # type: ignore[arg-type]


def _between(a: date, b: date) -> int:
    return sessions_between(a, b, frozenset())


def _ev(
    n: int,
    key: str = BULL,
    *,
    symbol: str = "INFY",
    valid: date = AS_OF,
    cluster: str | None = None,
    known: datetime | None = None,
    half_life: float = 3.0,
) -> LiveEvidence:
    kind, strength = key.split(":")
    return LiveEvidence(
        evidence_id=f"ev-{n}",
        symbol=symbol,
        key=key,
        evidence_type=kind,
        strength=strength,
        source="technical",
        cluster_id=cluster if cluster is not None else f"c-{n}",
        valid_date=valid,
        known_time=known or datetime(2026, 11, 17, 11, 0, tzinfo=UTC) + timedelta(seconds=n),
        half_life_sessions=half_life,
    )


def _state(*events: LiveEvidence, **cfg: object) -> BeliefState:
    state = BeliefState(_config(**cfg), _between)
    for ev in events:
        assert state.apply(ev, AS_OF) is None
    return state
