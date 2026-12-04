"""Belief engine, run point in time for one trading day (PHASE-04 §6.1-6.5).

Everything a day's belief uses is fixed by that day's close:

- Evidence events come from the bars up to the session (`events_on_session` reads nothing later).
- Likelihood-ratio tables are fitted only on sessions whose horizon matured on or before the day.
- Reliability weights and tempering are fitted only on beliefs whose forecast resolved by then.

So a backfill over past days produces the beliefs a live run would have produced, and the Auditor
can score them honestly. A belief becomes a `belief_v1` forecast: the production model's quantiles,
with the belief's scenario probabilities in place of the model's.

The orchestration lives in the Auditor service because belief forecasts are issued through the
forecast ledger and scored by the same Auditor. A separate service would add deployment cost with
no benefit at this scale.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any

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
from stocksense_belief.engine import WeightedEvidence, compute_belief
from stocksense_belief.evidence import MIN_HISTORY, EvidenceEvent, events_on_session
from stocksense_belief.lr import LabelledSession, LRTable, fit_lr_table
from stocksense_belief.no_edge import no_edge_reasons
from stocksense_belief.regimes import regime_mismatches
from stocksense_belief.reliability import ResolvedBelief, reliability_weights
from stocksense_belief.tempering import fit_tempering
from stocksense_belief.track import EDGE_RULE_FROM, ResolvedMove, fit_shift_track
from stocksense_clock import IST
from stocksense_data_access import BarsRepository, ForecastsRepository, PostgresPool
from stocksense_data_access.belief_hot_copy import BeliefHotCopy
from stocksense_data_access.belief_repo import (
    BeliefRepository,
    BeliefRow,
    EvidenceRow,
    LRRow,
    ResolvedBeliefRow,
)
from stocksense_domain import Scenario, Symbol, latest_price_jump, price_jump_steps
from stocksense_quant.features import log_returns
from stocksense_quant.forecaster import IssuedForecast, forecast_id_for
from stocksense_quant.market_regime import regime_history
from stocksense_quant.scenarios import scenario_label
from stocksense_quant.volatility import ewma_sigma_horizon

from stocksense_auditor.forecast_io import to_new

BELIEF_MODEL = "belief_v1"
HORIZONS: tuple[int, ...] = (1, 5, 20)
SOURCES: tuple[str, ...] = ("technical", "quant")
LOOKBACK_SESSIONS = 30  # events older than this have decayed to under 1% of their weight
STALE_CALENDAR_DAYS = 4  # a close older than a long weekend means the feed has gaps
_HISTORY_START = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class SymbolHistory:
    """Point-in-time views of one symbol's daily bars. Index t uses only data up to session t."""

    symbol: str
    dates: tuple[date, ...]
    opens: tuple[float, ...]
    closes: tuple[float, ...]
    volumes: tuple[float, ...]
    events: tuple[tuple[EvidenceEvent, ...], ...]
    sigma: Mapping[int, tuple[float, ...]]

    def index_of(self, day: date) -> int | None:
        try:
            return self.dates.index(day)
        except ValueError:
            return None


def build_history(symbol: str, bars: Sequence[Any]) -> SymbolHistory:
    """`bars` are `stocksense_domain.Bar`s in ascending order. Dates are IST trading sessions."""
    dates = tuple(bar.bar_start.astimezone(IST).date() for bar in bars)
    opens = tuple(float(bar.open) for bar in bars)
    closes = tuple(float(bar.close) for bar in bars)
    volumes = tuple(float(bar.volume) for bar in bars)
    events = tuple(
        tuple(events_on_session(closes, opens, volumes, t)) if t >= MIN_HISTORY else ()
        for t in range(len(closes))
    )
    rets = log_returns(closes)  # rets[i] is the return ending at close i + 1
    sigma: dict[int, tuple[float, ...]] = {}
    for horizon in HORIZONS:
        # Sigma at close t uses the returns ending at closes 1..t, which is rets[:t].
        sigma[horizon] = tuple(
            ewma_sigma_horizon(rets[:t], horizon) if t >= MIN_HISTORY else 0.0
            for t in range(len(closes))
        )
    return SymbolHistory(
        symbol=symbol,
        dates=dates,
        opens=opens,
        closes=closes,
        volumes=volumes,
        events=events,
        sigma=sigma,
    )


async def load_histories(
    bars: BarsRepository, symbols: Sequence[str], until: datetime
) -> dict[str, SymbolHistory]:
    out: dict[str, SymbolHistory] = {}
    for symbol in symbols:
        rows = await bars.read_bars("1d", Symbol(symbol), _HISTORY_START, until)
        if rows:
            out[symbol] = build_history(symbol, rows)
    return out


def labelled_sessions(
    histories: Mapping[str, SymbolHistory], cutoff: date, only: Collection[date] | None = None
) -> list[LabelledSession]:
    """Every session whose horizon matured on or before `cutoff`, with the keys that fired on it
    and the scenario it realised. Nothing after `cutoff` is read.

    Sessions touched by a price jump (an unadjusted split or bonus) are left out: those whose
    outcome straddles it, and the `MIN_HISTORY` sessions from it on, whose averages, volatility
    and events are computed partly on the other price scale. Once the provider restates the
    history the jump disappears and they are all used again."""
    sessions: list[LabelledSession] = []
    for history in histories.values():
        n = len(history.closes)
        steps = price_jump_steps(history.closes)
        for horizon in HORIZONS:
            for t in range(MIN_HISTORY, n):
                j = t + horizon
                if j >= n or history.dates[j] > cutoff:
                    break
                if any(step - horizon <= t < step + MIN_HISTORY for step in steps):
                    continue
                if only is not None and history.dates[t] not in only:
                    continue
                sigma = history.sigma[horizon][t]
                if sigma <= 0.0:
                    continue
                forward = math.log(history.closes[j] / history.closes[t])
                keys = tuple(event.key for event in history.events[t])
                sessions.append(LabelledSession(keys, horizon, scenario_label(forward, sigma)))
    return sessions


def regime_check(
    histories: Mapping[str, SymbolHistory], overall: LRTable, as_of: date
) -> tuple[str, dict[int, tuple[str, ...]]] | None:
    """Today's market regime and, by horizon, the evidence keys that have not worked on sessions
    like it. None when the regime cannot be read."""
    labels = regime_history(
        {s: dict(zip(h.dates, h.closes, strict=True)) for s, h in sorted(histories.items())},
        as_of,
    )
    if as_of not in labels:
        return None
    today = labels[as_of]
    alike = frozenset(day for day, label in labels.items() if label == today)
    in_regime = fit_lr_table(
        labelled_sessions(histories, cutoff=as_of, only=alike),
        version=f"{overall.version}-{today}",
        fitted_through=as_of,
    )
    return today, {h: regime_mismatches(overall, in_regime, h) for h in HORIZONS}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def _resolved_records(rows: Sequence[ResolvedBeliefRow], horizon: int) -> list[ResolvedBelief]:
    return [
        ResolvedBelief(
            realised=Scenario(row.realised_scenario),
            prior={Scenario(k): v for k, v in row.prior.items()},
            raw={Scenario(k): v for k, v in row.raw.items()},
            raw_by_source={
                src: {Scenario(k): v for k, v in parts.items()}
                for src, parts in row.raw_by_source.items()
            },
            unit_by_source={
                src: {Scenario(k): v for k, v in parts.items()}
                for src, parts in row.unit_raw_by_source.items()
            },
            tau=row.tau,
        )
        for row in rows
        if row.horizon == horizon
    ]


def _resolved_moves(rows: Sequence[ResolvedBeliefRow]) -> list[ResolvedMove]:
    """One move per resolved belief (a rerun of a day can leave several versions; the last wins)."""
    latest: dict[tuple[str, int, date], ResolvedBeliefRow] = {}
    for row in rows:
        latest[(row.symbol, row.horizon, row.maturity_date)] = row
    return [
        ResolvedMove(row.horizon, row.prior, row.probabilities, row.realised_scenario)
        for _, row in sorted(latest.items())
    ]


def _items_for(
    history: SymbolHistory,
    idx: int,
    horizon: int,
    reliability: Mapping[tuple[str, int], float],
) -> list[WeightedEvidence]:
    items: list[WeightedEvidence] = []
    for s in range(max(0, idx - LOOKBACK_SESSIONS), idx + 1):
        day = history.dates[s]
        for event in history.events[s]:
            items.append(
                WeightedEvidence(
                    key=event.key,
                    source=event.source,
                    cluster_id=f"{history.symbol}|{day.isoformat()}|{event.family}",
                    age_sessions=idx - s,
                    half_life_sessions=event.half_life_sessions,
                    reliability=reliability.get((event.source, horizon), 1.0),
                )
            )
    return items


def _skeptic_checks(
    as_of: date,
    history: SymbolHistory,
    idx: int,
    items: Sequence[WeightedEvidence],
    lr: LRTable,
    horizon: int,
    regime_mismatched: Collection[str] = (),
) -> list[Challenge]:
    """Run the Skeptic's deterministic checks on the evidence feeding one belief. Weights here
    are reliability times decay, before the cluster discount, so each check sees how much each
    story and key contributes."""
    key_weights: dict[str, float] = {}
    cluster_weights: dict[str, float] = {}
    cluster_keys: dict[str, set[str]] = {}
    evidence_dates: dict[str, date] = {}
    for item in items:
        weight = item.reliability * 0.5 ** (item.age_sessions / item.half_life_sessions)
        key_weights[item.key] = key_weights.get(item.key, 0.0) + weight
        cluster_weights[item.cluster_id] = cluster_weights.get(item.cluster_id, 0.0) + weight
        cluster_keys.setdefault(item.cluster_id, set()).add(item.key)
        day = history.dates[idx - item.age_sessions]
        evidence_dates[item.key] = max(evidence_dates.get(item.key, day), day)
    return run_skeptic(
        as_of=as_of,
        last_bar=history.dates[idx],
        evidence_dates=evidence_dates,
        key_weights=key_weights,
        cluster_weights=cluster_weights,
        cluster_keys={c: tuple(sorted(keys)) for c, keys in cluster_keys.items()},
        observations={key: lr.observations(key, horizon) for key in key_weights},
        total_weight=sum(key_weights.values()),
        regime_mismatched=regime_mismatched,
    )


def _challenge_dict(challenge: Challenge) -> dict[str, Any]:
    return {
        "check": challenge.check,
        "action": challenge.action,
        "target_keys": list(challenge.target_keys),
        "factor": challenge.factor,
    }


def _evidence_rows(
    symbol: str, history: SymbolHistory, idx: int, known_time: datetime
) -> list[EvidenceRow]:
    day = history.dates[idx]
    return [
        EvidenceRow(
            evidence_id=_digest(f"{symbol}|{day.isoformat()}|{event.key}"),
            symbol=symbol,
            evidence_key=event.key,
            evidence_type=event.evidence_type,
            strength=event.strength,
            source=event.source,
            cluster_id=f"{symbol}|{day.isoformat()}|{event.family}",
            valid_date=day,
            known_time=known_time,
            half_life_sessions=event.half_life_sessions,
        )
        for event in history.events[idx]
    ]


def _lr_rows(lr: LRTable) -> list[LRRow]:
    rows: list[LRRow] = []
    for horizon, rates in lr.base_rates.items():
        for scenario, probability in rates.items():
            rows.append(
                LRRow(
                    table_version=lr.version,
                    evidence_key="*",
                    horizon=horizon,
                    scenario=scenario.value,
                    lr=probability,
                    n_obs=lr.base_n[horizon],
                    fitted_through=lr.fitted_through,
                )
            )
    for (key, horizon), ratios in lr.lr.items():
        for scenario, ratio in ratios.items():
            rows.append(
                LRRow(
                    table_version=lr.version,
                    evidence_key=key,
                    horizon=horizon,
                    scenario=scenario.value,
                    lr=ratio,
                    n_obs=lr.observations(key, horizon),
                    fitted_through=lr.fitted_through,
                )
            )
    return rows


@dataclass
class BeliefDaySummary:
    as_of: date
    lr_table: LRTable
    reliability: dict[tuple[str, int], float]
    tempering: dict[int, float]
    beliefs: int = 0
    no_edge: int = 0
    skipped: int = 0
    forecasts: list[IssuedForecast] = field(default_factory=list)


async def run_beliefs_for_day(
    as_of: date,
    *,
    histories: Mapping[str, SymbolHistory],
    production: Mapping[tuple[str, int], IssuedForecast],
    calibration_failing: Mapping[int, bool],
    pool: PostgresPool,
    known_time: datetime,
    origin: str,
    hot_copy: BeliefHotCopy | None = None,
    on_evidence: Callable[[list[EvidenceRow]], Awaitable[None]] | None = None,
) -> BeliefDaySummary:
    """Compute and persist every symbol's belief for `as_of`. Idempotent: rerunning a day writes
    the same ids and skips what already exists.

    PHASE-04 §16 (2026-10-13): when `hot_copy` is given, every belief is also written to its
    Redis hot copy (`belief:{symbol}:{horizon}`), even on a rerun that skips the Postgres insert —
    the ledger stays idempotent, but the cache should always reflect the latest computed belief."""
    beliefs_repo = BeliefRepository(pool)
    forecasts_repo = ForecastsRepository(pool)

    lr = fit_lr_table(
        labelled_sessions(histories, cutoff=as_of),
        version=f"lr-{as_of.isoformat()}",
        fitted_through=as_of,
    )

    resolved = await beliefs_repo.resolved_beliefs(as_of)
    reliability: dict[tuple[str, int], float] = {}
    reliability_counts: dict[tuple[str, int], int] = {}
    tempering: dict[int, float] = {}
    tempering_counts: dict[int, int] = {}
    for horizon in HORIZONS:
        records = _resolved_records(resolved, horizon)
        for source, weight in reliability_weights(records, SOURCES).items():
            reliability[(source, horizon)] = weight
            reliability_counts[(source, horizon)] = len(records)
        tempering[horizon] = fit_tempering(records)
        tempering_counts[horizon] = len(records)
    # B9: has a move of each size paid off before? Point in time like the fits above.
    track = fit_shift_track(_resolved_moves(resolved)) if as_of >= EDGE_RULE_FROM else None

    checked = regime_check(histories, lr, as_of) if as_of >= REGIME_CHECK_FROM else None
    mismatched = checked[1] if checked else {}

    summary = BeliefDaySummary(
        as_of=as_of, lr_table=lr, reliability=reliability, tempering=tempering
    )
    evidence: list[EvidenceRow] = []

    for symbol, history in sorted(histories.items()):
        idx = history.index_of(as_of)
        if idx is None:
            summary.skipped += 1
            continue
        evidence.extend(_evidence_rows(symbol, history, idx, known_time))
        data_stale = (as_of - history.dates[-1]).days > STALE_CALENDAR_DAYS
        jump = latest_price_jump(history.dates[: idx + 1], history.closes[: idx + 1])
        for horizon in HORIZONS:
            issued = production.get((symbol, horizon))
            if issued is None or horizon not in lr.base_rates:
                # No production forecast, or no matured outcome yet to form a base rate from.
                summary.skipped += 1
                continue
            items = _items_for(history, idx, horizon, reliability)
            challenges = _skeptic_checks(
                as_of, history, idx, items, lr, horizon, mismatched.get(horizon, ())
            )
            if as_of >= SENSITIVITY_FROM:
                # F-25: shared with the live engine, so both paths produce the same belief.
                fragile = sensitivity_keys(
                    apply_downweights(items, challenges), lr, horizon, tempering[horizon]
                )
                if fragile:
                    challenges.append(Challenge("sensitivity", "widen", fragile, SENSITIVITY_WIDEN))
            result = compute_belief(
                apply_downweights(items, challenges),
                lr,
                horizon,
                tau=tempering[horizon],
            )
            width80 = (issued.quantiles[0.9] - issued.quantiles[0.1]) * widen_factor(challenges)
            reasons = no_edge_reasons(
                result.probabilities,
                horizon=horizon,
                width80=width80,
                total_weight=result.total_weight,
                calibration_failing=calibration_failing.get(horizon, False),
                data_stale=data_stale,
                evidence_ignored=tempering[horizon] <= 0.0,
                prior=result.prior,
                track=track,
            )
            if jump is not None and as_of >= EDGE_RULE_FROM:
                reasons.insert(0, jump.describe())
            if is_blocked(challenges):
                blocked_by = sorted({c.check for c in challenges if c.action == "block"})
                reasons.append(f"skeptic blocked the belief: {', '.join(blocked_by)}")
            probabilities = {s.value: result.probabilities[s] for s in Scenario}
            top_keys = [[key, weight] for key, weight in result.top_keys()]
            challenge_dicts = [_challenge_dict(c) for c in challenges]
            await beliefs_repo.insert_belief(
                BeliefRow(
                    belief_id=_digest(f"{symbol}|{as_of.isoformat()}|{horizon}|belief"),
                    forecast_id=forecast_id_for(symbol, as_of, horizon, BELIEF_MODEL),
                    symbol=symbol,
                    horizon=horizon,
                    issue_date=as_of,
                    tau=result.tau,
                    lr_table_version=lr.version,
                    prior={s.value: result.prior[s] for s in Scenario},
                    raw={s.value: result.raw[s] for s in Scenario},
                    raw_by_source={
                        src: {s.value: parts[s] for s in Scenario}
                        for src, parts in result.raw_by_source.items()
                    },
                    probabilities=probabilities,
                    total_weight=result.total_weight,
                    top_keys=top_keys,
                    no_edge=bool(reasons),
                    no_edge_reasons=reasons,
                    known_time=known_time,
                    challenges=challenge_dicts,
                    unit_raw_by_source={
                        src: {s.value: parts[s] for s in Scenario}
                        for src, parts in result.unit_raw_by_source.items()
                    },
                )
            )
            if hot_copy is not None:
                await hot_copy.set_belief(
                    symbol,
                    horizon,
                    {
                        "symbol": symbol,
                        "horizon": horizon,
                        "issue_date": as_of,
                        "probabilities": probabilities,
                        "total_weight": result.total_weight,
                        "top_keys": top_keys,
                        "no_edge": bool(reasons),
                        "no_edge_reasons": reasons,
                        "challenges": challenge_dicts,
                    },
                )
            belief_forecast = replace(
                issued,
                forecast_id=forecast_id_for(symbol, as_of, horizon, BELIEF_MODEL),
                model=BELIEF_MODEL,
                scenario_probs=dict(result.probabilities),
            )
            await forecasts_repo.insert_forecast(
                to_new(belief_forecast, origin=origin, known_time=known_time)
            )
            summary.forecasts.append(belief_forecast)
            summary.beliefs += 1
            summary.no_edge += 1 if reasons else 0

    await beliefs_repo.insert_evidence(evidence)
    if on_evidence is not None and evidence:
        await on_evidence(evidence)  # tell the live engine; ids are the ledger's own
    await beliefs_repo.insert_lr_table(_lr_rows(lr))
    if checked:
        await beliefs_repo.save_regime_check(as_of, *checked)
    await beliefs_repo.save_reliability(as_of, reliability, reliability_counts)
    await beliefs_repo.save_tempering(as_of, tempering, tempering_counts)
    return summary
