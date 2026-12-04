"""The belief engine's in-memory state and update rule (PHASE-04 §6.4, ARCHITECTURE §6.4).

State per symbol is the list of evidence still inside the look-back window. A belief for
(symbol, horizon, as_of) is a pure function of that evidence and the engine's configuration (the
likelihood-ratio table, source reliability, tempering). Nothing here reads a clock, a database or
the network, so the same inputs always give the same belief, bit for bit:

* Evidence is validated at the boundary and **rejected, not repaired** (E-14 to E-19).
* Evidence is processed in `(known_time, event_id)` order, and summed in the fixed order that
  `stocksense_belief.engine.compute_belief` already guarantees (E-07).
* `rebuild` reconstructs the whole state from the ledger as of any `known_before`; the property
  "rebuild equals live" is tested (E-05).
* `decay_tick` re-evaluates every belief with no new evidence, so stale confidence drifts back
  toward the prior (E-04).

No `tenant_id` appears anywhere in this module: beliefs are class S, shared market-wide data
(E-01), and a test asserts it.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Final

from stocksense_agents.skeptic import Challenge, run_skeptic
from stocksense_belief.challenges import (
    REGIME_CHECK_FROM,
    SENSITIVITY_FROM,
    SENSITIVITY_WIDEN,
    apply_downweights,
    is_blocked,
    sensitivity_keys,
    widen_factor,
)
from stocksense_belief.engine import BeliefResult, WeightedEvidence, compute_belief
from stocksense_belief.evidence import EVIDENCE_TYPES
from stocksense_belief.lr import LRTable
from stocksense_belief.no_edge import no_edge_reasons
from stocksense_belief.track import EDGE_RULE_FROM, ShiftTrack
from stocksense_clock import IST
from stocksense_domain import Scenario
from stocksense_observability.metrics import counter

HORIZONS: Final[tuple[int, ...]] = (1, 5, 20)
LOOKBACK_SESSIONS: Final = 30  # older evidence has decayed to under 1 percent of its weight
MAX_HALF_LIFE_SESSIONS: Final = 60.0
STALE_CALENDAR_DAYS: Final = 4

evidence_rejected_total = counter(
    "evidence_rejected", "Evidence refused at the belief engine boundary, by reason", ["reason"]
)

# Rejection reasons. The strings are metric label values: keep them stable.
UNKNOWN_TYPE: Final = "unknown_evidence_type"
KEY_MISMATCH: Final = "key_does_not_match_type_and_strength"
UNKNOWN_SOURCE: Final = "unregistered_source"
NO_LR_ENTRY: Final = "no_likelihood_ratio_entry"
BAD_HALF_LIFE: Final = "half_life_out_of_bounds"
KNOWN_BEFORE_VALID: Final = "known_time_before_valid_time"
AFTER_WATERMARK: Final = "valid_time_after_snapshot_watermark"

SessionsBetween = Callable[[date, date], int]


@dataclass(frozen=True)
class LiveEvidence:
    """One validated-able piece of evidence. `evidence_id` is deterministic, so the same fact
    arriving twice (a redelivery, or a rebuild) is the same fact."""

    evidence_id: str
    symbol: str
    key: str  # "<evidence_type>:<strength>"
    evidence_type: str
    strength: str
    source: str
    cluster_id: str
    valid_date: date
    known_time: datetime
    half_life_sessions: float


@dataclass(frozen=True)
class EngineConfig:
    lr: LRTable
    reliability: Mapping[tuple[str, int], float]
    tau: Mapping[int, float]
    known_sources: frozenset[str]
    calibration_failing: Mapping[int, bool] = field(default_factory=dict)
    # B9: past moves by (horizon, size bucket) and whether they beat the base rate.
    shift_track: ShiftTrack = field(default_factory=dict)
    # Keys that have not worked in the current market regime, by horizon (the daily run's check).
    regime_mismatched: Mapping[int, tuple[str, ...]] = field(default_factory=dict)
    horizons: tuple[int, ...] = HORIZONS
    lookback_sessions: int = LOOKBACK_SESSIONS
    strict_lr: bool = True  # reject keys the likelihood-ratio table has never seen


@dataclass(frozen=True)
class LiveBelief:
    symbol: str
    horizon: int
    as_of: date
    result: BeliefResult
    challenges: tuple[Challenge, ...]
    no_edge_reasons: tuple[str, ...]
    lr_table_version: str
    version: str  # digest of the exact inputs

    @property
    def no_edge(self) -> bool:
        return bool(self.no_edge_reasons)

    @property
    def probabilities(self) -> dict[str, float]:
        return {s.value: self.result.probabilities[s] for s in Scenario}


def validate_evidence(
    ev: LiveEvidence, config: EngineConfig, as_of: date, *, record: bool = True
) -> str | None:
    """The reason `ev` must be refused, or None. Order is fixed so the reason is deterministic."""
    reason = _rejection(ev, config, as_of)
    if reason is not None and record:
        evidence_rejected_total.labels(reason=reason).inc()
    return reason


def _rejection(ev: LiveEvidence, config: EngineConfig, as_of: date) -> str | None:
    if ev.evidence_type not in EVIDENCE_TYPES:
        return UNKNOWN_TYPE
    if ev.key != f"{ev.evidence_type}:{ev.strength}":
        return KEY_MISMATCH
    if ev.source not in config.known_sources:
        return UNKNOWN_SOURCE
    if config.strict_lr and not any(
        key == ev.key for (key, _h) in config.lr.n_obs
    ):  # never fabricate a likelihood ratio for a key the table has not seen
        return NO_LR_ENTRY
    if not 0.0 < ev.half_life_sessions <= MAX_HALF_LIFE_SESSIONS:
        return BAD_HALF_LIFE
    if ev.known_time.astimezone(IST).date() < ev.valid_date:
        return KNOWN_BEFORE_VALID
    if ev.valid_date > as_of:
        return AFTER_WATERMARK
    return None


def _digest(parts: Iterable[str]) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


class BeliefState:
    """Evidence per symbol plus everything needed to turn it into beliefs."""

    def __init__(self, config: EngineConfig, sessions_between: SessionsBetween) -> None:
        self.config = config
        self._sessions_between = sessions_between
        self._evidence: dict[str, dict[str, LiveEvidence]] = defaultdict(dict)
        self._data_through: dict[str, date] = {}
        self._width80: dict[tuple[str, int], float] = {}
        self._jumps: dict[str, str] = {}
        self._raised: dict[str, dict[str, Challenge]] = defaultdict(dict)

    # --- inputs ---
    def note_bar(self, symbol: str, session: date) -> None:
        """The latest daily bar the engine knows of; staleness is judged against it."""
        if session > self._data_through.get(symbol, date.min):
            self._data_through[symbol] = session

    def note_price_jump(self, symbol: str, description: str) -> None:
        """The symbol's recent closes hold a step that looks like an unadjusted corporate action,
        so its beliefs are no edge, with this as the reason."""
        self._jumps[symbol] = description

    def set_width80(self, symbol: str, horizon: int, width: float) -> None:
        """Width of the production model's 80 percent interval, for the no-edge width rule."""
        self._width80[(symbol, horizon)] = width

    def add_challenge(self, symbol: str, challenge_id: str, challenge: Challenge) -> None:
        """A challenge raised outside the engine (the LLM Skeptic, a human). It lasts until the
        symbol's next rebuild; a repeated id replaces itself. It can only lower confidence."""
        self._raised[symbol][challenge_id] = challenge

    def apply(self, ev: LiveEvidence, as_of: date) -> str | None:
        """Take one piece of evidence. Returns the rejection reason, or None when accepted
        (including when it was already known, which changes nothing)."""
        reason = validate_evidence(ev, self.config, as_of)
        if reason is not None:
            return reason
        self._evidence[ev.symbol].setdefault(ev.evidence_id, ev)
        return None

    def prune(self, as_of: date) -> int:
        """Drop evidence older than the look-back. Returns how many were dropped."""
        dropped = 0
        limit = self.config.lookback_sessions
        for items in self._evidence.values():  # order-independent: drops by age, one at a time
            expired = [
                i
                for i, ev in items.items()  # order-independent: membership test per item
                if self._age(ev, as_of) > limit
            ]
            for evidence_id in expired:
                del items[evidence_id]
                dropped += 1
        return dropped

    # --- outputs ---
    @property
    def symbols(self) -> list[str]:
        return sorted(
            s for s, items in self._evidence.items() if items
        )  # order-independent: independent per-key work

    def all_evidence(self) -> list[LiveEvidence]:
        """Every evidence item currently held, in a fixed order."""
        return [ev for symbol in self.symbols for ev in self.evidence_for(symbol)]

    def evidence_for(self, symbol: str) -> list[LiveEvidence]:
        return sorted(
            self._evidence.get(symbol, {}).values(), key=lambda e: (e.known_time, e.evidence_id)
        )

    def _age(self, ev: LiveEvidence, as_of: date) -> int:
        return self._sessions_between(ev.valid_date, as_of)

    def belief(self, symbol: str, horizon: int, as_of: date) -> LiveBelief | None:
        """The belief for (symbol, horizon) as of a session, or None when no base rate exists
        for the horizon yet (nothing matured to form one)."""
        config = self.config
        if horizon not in config.lr.base_rates:
            return None
        usable = [
            ev
            for ev in self.evidence_for(symbol)
            if ev.valid_date <= as_of and self._age(ev, as_of) <= config.lookback_sessions
        ]
        items = [
            WeightedEvidence(
                key=ev.key,
                source=ev.source,
                cluster_id=ev.cluster_id,
                age_sessions=self._age(ev, as_of),
                half_life_sessions=ev.half_life_sessions,
                reliability=config.reliability.get((ev.source, horizon), 1.0),
            )
            for ev in usable
        ]
        last_bar = self._data_through.get(symbol, as_of)
        challenges = self._skeptic(as_of, last_bar, usable, items, horizon)
        challenges += [self._raised[symbol][i] for i in sorted(self._raised.get(symbol, {}))]
        tau = config.tau.get(horizon, 1.0)
        if as_of >= SENSITIVITY_FROM:
            # F-25, shared with the end-of-day job so both paths produce the same belief.
            fragile = sensitivity_keys(
                apply_downweights(items, challenges), config.lr, horizon, tau
            )
            if fragile:
                challenges.append(Challenge("sensitivity", "widen", fragile, SENSITIVITY_WIDEN))
        result = compute_belief(apply_downweights(items, challenges), config.lr, horizon, tau=tau)
        width = self._width80.get((symbol, horizon), 0.0) * widen_factor(challenges)
        reasons = no_edge_reasons(
            result.probabilities,
            horizon=horizon,
            width80=width,
            total_weight=result.total_weight,
            calibration_failing=config.calibration_failing.get(horizon, False),
            data_stale=(as_of - last_bar).days > STALE_CALENDAR_DAYS,
            evidence_ignored=tau <= 0.0,
            prior=result.prior,
            track=config.shift_track if as_of >= EDGE_RULE_FROM else None,
        )
        if symbol in self._jumps and as_of >= EDGE_RULE_FROM:
            reasons.insert(0, self._jumps[symbol])
        if is_blocked(challenges):
            blocked_by = sorted({c.check for c in challenges if c.action == "block"})
            reasons.append(f"skeptic blocked the belief: {', '.join(blocked_by)}")
        version = _digest(
            [
                symbol,
                str(horizon),
                as_of.isoformat(),
                config.lr.version,
                repr(tau),
                *(f"{k[0]}:{k[1]}={config.reliability[k]!r}" for k in sorted(config.reliability)),
                *sorted(ev.evidence_id for ev in usable),
                *(
                    f"{c.check}:{','.join(c.target_keys)}"
                    for c in challenges
                    if c.check == "regime_mismatch"
                ),
                *(f"challenge:{i}" for i in sorted(self._raised.get(symbol, {}))),
                # The outcome is part of the identity: the ledger keeps one row per version, so a
                # belief first written as no edge (stale data) must not shadow the same belief once
                # the data is fresh.
                # Always present, even with no reasons: an empty list must still differ from the
                # versions written before the outcome was part of the identity.
                f"no_edge:{'|'.join(reasons)}",
            ]
        )
        return LiveBelief(
            symbol=symbol,
            horizon=horizon,
            as_of=as_of,
            result=result,
            challenges=tuple(challenges),
            no_edge_reasons=tuple(reasons),
            lr_table_version=config.lr.version,
            version=version,
        )

    def _skeptic(
        self,
        as_of: date,
        last_bar: date,
        usable: Sequence[LiveEvidence],
        items: Sequence[WeightedEvidence],
        horizon: int,
    ) -> list[Challenge]:
        key_weights: dict[str, float] = {}
        cluster_weights: dict[str, float] = {}
        cluster_keys: dict[str, set[str]] = {}
        evidence_dates: dict[str, date] = {}
        for ev, item in zip(usable, items, strict=True):
            weight = item.reliability * 0.5 ** (item.age_sessions / item.half_life_sessions)
            key_weights[item.key] = key_weights.get(item.key, 0.0) + weight
            cluster_weights[item.cluster_id] = cluster_weights.get(item.cluster_id, 0.0) + weight
            cluster_keys.setdefault(item.cluster_id, set()).add(item.key)
            evidence_dates[item.key] = max(
                evidence_dates.get(item.key, ev.valid_date), ev.valid_date
            )
        return run_skeptic(
            as_of=as_of,
            last_bar=last_bar,
            evidence_dates=evidence_dates,
            key_weights=key_weights,
            cluster_weights=cluster_weights,
            cluster_keys={
                c: tuple(sorted(keys)) for c, keys in cluster_keys.items()
            },  # order-independent: independent per-key work
            observations={key: self.config.lr.observations(key, horizon) for key in key_weights},
            total_weight=sum(key_weights.values()),
            regime_mismatched=(
                self.config.regime_mismatched.get(horizon, ()) if as_of >= REGIME_CHECK_FROM else ()
            ),
        )

    def beliefs_for(self, symbol: str, as_of: date) -> list[LiveBelief]:
        out: list[LiveBelief] = []
        for horizon in self.config.horizons:
            belief = self.belief(symbol, horizon, as_of)
            if belief is not None:
                out.append(belief)
        return out

    def decay_tick(self, as_of: date) -> list[LiveBelief]:
        """Re-evaluate every belief that has evidence, with no new evidence. Confidence in old
        evidence halves every half-life, so beliefs drift toward the prior while nothing new
        arrives. Evidence past the look-back is dropped first."""
        self.prune(as_of)
        out: list[LiveBelief] = []
        for symbol in self.symbols:
            out.extend(self.beliefs_for(symbol, as_of))
        return out


def rebuild(
    config: EngineConfig,
    sessions_between: SessionsBetween,
    evidence: Iterable[LiveEvidence],
    *,
    as_of: date,
    known_before: datetime,
    bars: Mapping[str, date] | None = None,
    width80: Mapping[tuple[str, int], float] | None = None,
    jumps: Mapping[str, str] | None = None,
) -> BeliefState:
    """Reconstruct the state from the ledger as the engine would have held it at `known_before`.
    Only evidence known by then is used, in `(known_time, event_id)` order, so a rebuild at a past
    instant reproduces what a live engine saw at that instant."""
    state = BeliefState(config, sessions_between)
    for ev in sorted(evidence, key=lambda e: (e.known_time, e.evidence_id)):
        if ev.known_time <= known_before:
            state.apply(ev, as_of)
    for symbol, session in (bars or {}).items():  # order-independent: independent per-key work
        state.note_bar(symbol, session)
    for symbol, description in (jumps or {}).items():  # order-independent: independent per key
        state.note_price_jump(symbol, description)
    for (symbol, horizon), width in (
        width80 or {}
    ).items():  # order-independent: independent per-key work
        state.set_width80(symbol, horizon, width)
    state.prune(as_of)
    return state


def canonical(belief: LiveBelief) -> str:
    """A stable text form of a belief, for byte-for-byte determinism checks (E-08)."""
    return json.dumps(
        {
            "symbol": belief.symbol,
            "horizon": belief.horizon,
            "as_of": belief.as_of.isoformat(),
            "version": belief.version,
            "probabilities": {k: repr(v) for k, v in sorted(belief.probabilities.items())},
            "total_weight": repr(belief.result.total_weight),
            "no_edge_reasons": list(belief.no_edge_reasons),
            "challenges": [
                (c.check, c.action, list(c.target_keys), c.factor) for c in belief.challenges
            ],
        },
        sort_keys=True,
    )
