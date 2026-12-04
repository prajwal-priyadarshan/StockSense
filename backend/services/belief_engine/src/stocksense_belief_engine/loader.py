"""Loading the engine's configuration and state from the ledger (E-05, E-06).

The ledger is the source of truth. On start, and on the `rebuild` command, the engine reads the
latest fitted likelihood-ratio table, reliability and tempering, then every piece of evidence still
inside the look-back window, and reconstructs its state exactly as a live engine would hold it.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from pathlib import Path

from stocksense_belief.evidence import EVIDENCE_TYPES
from stocksense_belief.lr import LRTable
from stocksense_belief.track import ResolvedMove, fit_shift_track
from stocksense_clock import load_holidays, sessions_between
from stocksense_data_access import PostgresPool
from stocksense_data_access.belief_repo import BeliefRepository, EvidenceRow, LRRow
from stocksense_domain import Scenario, latest_price_jump

from stocksense_belief_engine.state import (
    HORIZONS,
    LOOKBACK_SESSIONS,
    BeliefState,
    EngineConfig,
    LiveEvidence,
    SessionsBetween,
    rebuild,
)

# Calendar days that comfortably cover LOOKBACK_SESSIONS trading sessions plus holidays.
LOOKBACK_CALENDAR_DAYS = LOOKBACK_SESSIONS * 2 + 10
JUMP_SEARCH_CALENDAR_DAYS = 140  # covers the 90 sessions a price jump stays relevant


def session_counter() -> SessionsBetween:
    holidays = load_holidays()
    return lambda start, end: sessions_between(start, end, holidays)


def lr_table_from_rows(rows: list[LRRow]) -> LRTable | None:
    """Rebuild a table from `ledger.lr_tables`. Rows with key `*` carry the base rates."""
    if not rows:
        return None
    base_rates: dict[int, dict[Scenario, float]] = defaultdict(dict)
    base_n: dict[int, int] = {}
    lr: dict[tuple[str, int], dict[Scenario, float]] = defaultdict(dict)
    n_obs: dict[tuple[str, int], int] = {}
    for row in rows:
        scenario = Scenario(row.scenario)
        if row.evidence_key == "*":
            base_rates[row.horizon][scenario] = row.lr
            base_n[row.horizon] = row.n_obs
        else:
            lr[(row.evidence_key, row.horizon)][scenario] = row.lr
            n_obs[(row.evidence_key, row.horizon)] = row.n_obs
    return LRTable(
        version=rows[0].table_version,
        fitted_through=rows[0].fitted_through,
        base_rates={h: dict(v) for h, v in base_rates.items()},
        base_n=base_n,
        lr={k: dict(v) for k, v in lr.items()},
        n_obs=n_obs,
    )


def to_live(row: EvidenceRow) -> LiveEvidence:
    return LiveEvidence(
        evidence_id=row.evidence_id,
        symbol=row.symbol,
        key=row.evidence_key,
        evidence_type=row.evidence_type,
        strength=row.strength,
        source=row.source,
        cluster_id=row.cluster_id,
        valid_date=row.valid_date,
        known_time=row.known_time,
        half_life_sessions=row.half_life_sessions,
    )


async def load_config(
    repo: BeliefRepository,
    calibration_failing: Mapping[int, bool] | None = None,
    as_of: date | None = None,
) -> EngineConfig | None:
    """The engine configuration from the fitted tables in force on `as_of` (default: the newest),
    or None before the first fit."""
    lr = lr_table_from_rows(await repo.latest_lr_rows(as_of))
    if lr is None:
        return None
    reliability = await repo.latest_reliability(as_of)
    tau = await repo.latest_tempering(as_of)
    # Latest version per resolved belief, the same set the end-of-day job fits its track from.
    latest = {
        (r.symbol, r.horizon, r.maturity_date): r
        for r in await repo.resolved_beliefs(as_of or date.max)
    }
    track = fit_shift_track(
        ResolvedMove(r.horizon, r.prior, r.probabilities, r.realised_scenario)
        for _, r in sorted(latest.items())
    )
    sources = frozenset({spec.source for spec in EVIDENCE_TYPES.values()})
    return EngineConfig(
        lr=lr,
        reliability=reliability,
        tau={h: tau.get(h, 1.0) for h in HORIZONS},
        known_sources=sources,
        calibration_failing=dict(calibration_failing or {}),
        shift_track=track,
        regime_mismatched=await repo.latest_regime_check(as_of),
        # The table stores only keys fitted on enough observations; a taxonomy-valid key that was
        # too rare to fit is correctly neutral (LR = 1), not unknown. Unknown types are refused by
        # the taxonomy check instead.
        strict_lr=False,
    )


async def last_bar_dates(pool: PostgresPool) -> dict[str, date]:
    query = (
        "SELECT symbol, max(bar_start AT TIME ZONE 'Asia/Kolkata')::date AS d "
        "FROM market.bars_1d GROUP BY symbol"
    )
    async with pool.connection() as conn:
        rows = await conn.fetch(query)
    return {str(r["symbol"]): r["d"] for r in rows}


async def price_jumps(pool: PostgresPool, as_of: date) -> dict[str, str]:
    """Symbols whose recent daily closes hold a step that looks like an unadjusted split or
    bonus, with the sentence that says so. The same rule the end-of-day job applies."""
    query = (
        "SELECT symbol, (bar_start AT TIME ZONE 'Asia/Kolkata')::date AS d, close "
        "FROM market.bars_1d "
        "WHERE (bar_start AT TIME ZONE 'Asia/Kolkata')::date BETWEEN $1 AND $2 "
        "ORDER BY symbol, bar_start"
    )
    async with pool.connection() as conn:
        rows = await conn.fetch(query, as_of - timedelta(days=JUMP_SEARCH_CALENDAR_DAYS), as_of)
    series: dict[str, tuple[list[date], list[float]]] = defaultdict(lambda: ([], []))
    for row in rows:
        days, closes = series[str(row["symbol"])]
        days.append(row["d"])
        closes.append(float(row["close"]))
    found = {s: latest_price_jump(days, closes) for s, (days, closes) in sorted(series.items())}
    return {s: jump.describe() for s, jump in found.items() if jump is not None}


async def production_widths(
    pool: PostgresPool, production: Mapping[int, str], as_of: date | None = None
) -> dict[tuple[str, int], float]:
    """Width of the 80 percent interval of the newest production forecast per (symbol, horizon)
    issued on or before `as_of` (default: the newest of all)."""
    widths: dict[tuple[str, int], float] = {}
    query = (
        "SELECT DISTINCT ON (symbol) symbol, quantiles FROM ledger.forecasts "
        "WHERE model = $1 AND horizon = $2 AND ($3::date IS NULL OR issue_date <= $3) "
        "ORDER BY symbol, issue_date DESC"
    )
    async with pool.connection() as conn:
        for horizon, model in production.items():
            for row in await conn.fetch(query, model, horizon, as_of):
                q = row["quantiles"]
                q = json.loads(q) if isinstance(q, str) else q
                widths[(str(row["symbol"]), horizon)] = float(q["0.9"]) - float(q["0.1"])
    return widths


def load_production(path: Path) -> dict[int, str]:
    return {int(h): m for h, m in json.loads(path.read_text()).items()}


async def rebuild_state(
    pool: PostgresPool,
    *,
    as_of: date,
    known_before: datetime,
    production_path: Path,
) -> BeliefState | None:
    """Reconstruct the engine's state from the ledger as of `known_before`."""
    repo = BeliefRepository(pool)
    config = await load_config(repo, as_of=as_of)
    if config is None:
        return None
    rows = await repo.evidence_since(as_of - timedelta(days=LOOKBACK_CALENDAR_DAYS))
    return rebuild(
        config,
        session_counter(),
        [to_live(r) for r in rows],
        as_of=as_of,
        known_before=known_before,
        bars=await last_bar_dates(pool),
        width80=await production_widths(pool, load_production(production_path), as_of),
        jumps=await price_jumps(pool, as_of),
    )
