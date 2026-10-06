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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any

from stocksense_belief.engine import WeightedEvidence, compute_belief
from stocksense_belief.evidence import MIN_HISTORY, EvidenceEvent, events_on_session
from stocksense_belief.lr import LabelledSession, LRTable, fit_lr_table
from stocksense_belief.no_edge import no_edge_reasons
from stocksense_belief.reliability import ResolvedBelief, reliability_weights
from stocksense_belief.tempering import fit_tempering
from stocksense_clock import IST
from stocksense_data_access import BarsRepository, ForecastsRepository, PostgresPool
from stocksense_data_access.belief_repo import (
    BeliefRepository,
    BeliefRow,
    EvidenceRow,
    LRRow,
    ResolvedBeliefRow,
)
from stocksense_domain import Scenario, Symbol
from stocksense_quant.features import log_returns
from stocksense_quant.forecaster import IssuedForecast, forecast_id_for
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
    histories: Mapping[str, SymbolHistory], cutoff: date
) -> list[LabelledSession]:
    """Every session whose horizon matured on or before `cutoff`, with the keys that fired on it
    and the scenario it realised. Nothing after `cutoff` is read."""
    sessions: list[LabelledSession] = []
    for history in histories.values():
        n = len(history.closes)
        for horizon in HORIZONS:
            for t in range(MIN_HISTORY, n):
                j = t + horizon
                if j >= n or history.dates[j] > cutoff:
                    break
                sigma = history.sigma[horizon][t]
                if sigma <= 0.0:
                    continue
                forward = math.log(history.closes[j] / history.closes[t])
                keys = tuple(event.key for event in history.events[t])
                sessions.append(LabelledSession(keys, horizon, scenario_label(forward, sigma)))
    return sessions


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
            tau=row.tau,
        )
        for row in rows
        if row.horizon == horizon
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
) -> BeliefDaySummary:
    """Compute and persist every symbol's belief for `as_of`. Idempotent: rerunning a day writes
    the same ids and skips what already exists."""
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
        for horizon in HORIZONS:
            issued = production.get((symbol, horizon))
            if issued is None or horizon not in lr.base_rates:
                # No production forecast, or no matured outcome yet to form a base rate from.
                summary.skipped += 1
                continue
            result = compute_belief(
                _items_for(history, idx, horizon, reliability),
                lr,
                horizon,
                tau=tempering[horizon],
            )
            reasons = no_edge_reasons(
                result.probabilities,
                horizon=horizon,
                width80=issued.quantiles[0.9] - issued.quantiles[0.1],
                total_weight=result.total_weight,
                calibration_failing=calibration_failing.get(horizon, False),
                data_stale=data_stale,
            )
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
                    probabilities={s.value: result.probabilities[s] for s in Scenario},
                    total_weight=result.total_weight,
                    top_keys=[[key, weight] for key, weight in result.top_keys()],
                    no_edge=bool(reasons),
                    no_edge_reasons=reasons,
                    known_time=known_time,
                )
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
    await beliefs_repo.insert_lr_table(_lr_rows(lr))
    await beliefs_repo.save_reliability(as_of, reliability, reliability_counts)
    await beliefs_repo.save_tempering(as_of, tempering, tempering_counts)
    return summary
