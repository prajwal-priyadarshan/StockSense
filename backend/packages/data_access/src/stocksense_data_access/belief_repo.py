"""Persistence for the belief engine (`ledger.evidence`, `ledger.lr_tables`,
`ledger.belief_versions`, `ledger.reliability`, `ledger.tempering`; PHASE-04 §6.1-6.5).

Plain types throughout, like the forecast repository, so data_access stays independent of the
belief and quant packages.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class EvidenceRow:
    evidence_id: str
    symbol: str
    evidence_key: str
    evidence_type: str
    strength: str
    source: str
    cluster_id: str
    valid_date: date
    known_time: datetime
    half_life_sessions: float


@dataclass(frozen=True)
class LRRow:
    table_version: str
    evidence_key: str
    horizon: int
    scenario: str
    lr: float
    n_obs: int
    fitted_through: date


@dataclass(frozen=True)
class BeliefRow:
    belief_id: str
    forecast_id: str
    symbol: str
    horizon: int
    issue_date: date
    tau: float
    lr_table_version: str
    prior: dict[str, float]
    raw: dict[str, float]
    raw_by_source: dict[str, dict[str, float]]
    probabilities: dict[str, float]
    total_weight: float
    top_keys: list[list[Any]]
    no_edge: bool
    no_edge_reasons: list[str]
    known_time: datetime
    challenges: list[dict[str, Any]] = field(default_factory=list)
    live: bool = False  # an intraday version from the engine; never feeds the reliability fit
    version: str | None = None
    unit_raw_by_source: dict[str, dict[str, float]] | None = None


@dataclass(frozen=True)
class ResolvedBeliefRow:
    symbol: str
    horizon: int
    maturity_date: date
    realised_scenario: str
    tau: float
    prior: dict[str, float]
    raw: dict[str, float]
    raw_by_source: dict[str, dict[str, float]]
    probabilities: dict[str, float]
    no_edge: bool = False
    extra: dict[str, Any] = field(default_factory=dict)
    unit_raw_by_source: dict[str, dict[str, float]] = field(default_factory=dict)


def _json(value: Any) -> Any:
    # asyncpg returns jsonb as text unless a codec is registered; accept both.
    if isinstance(value, str):
        return json.loads(value)
    return value


class BeliefRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def insert_evidence(self, rows: list[EvidenceRow]) -> None:
        if not rows:
            return
        query = (
            "INSERT INTO ledger.evidence (evidence_id, symbol, evidence_key, evidence_type, "
            "strength, source, cluster_id, valid_date, known_time, half_life_sessions) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10) ON CONFLICT (evidence_id) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [
                    (
                        r.evidence_id,
                        r.symbol,
                        r.evidence_key,
                        r.evidence_type,
                        r.strength,
                        r.source,
                        r.cluster_id,
                        r.valid_date,
                        r.known_time,
                        r.half_life_sessions,
                    )
                    for r in rows
                ],
            )

    async def insert_lr_table(self, rows: list[LRRow]) -> None:
        if not rows:
            return
        query = (
            "INSERT INTO ledger.lr_tables (table_version, evidence_key, horizon, scenario, lr, "
            "n_obs, fitted_through) VALUES ($1, $2, $3, $4, $5, $6, $7) "
            "ON CONFLICT (table_version, evidence_key, horizon, scenario) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [
                    (
                        r.table_version,
                        r.evidence_key,
                        r.horizon,
                        r.scenario,
                        r.lr,
                        r.n_obs,
                        r.fitted_through,
                    )
                    for r in rows
                ],
            )

    async def insert_belief(self, row: BeliefRow) -> bool:
        query = (
            "INSERT INTO ledger.belief_versions (belief_id, forecast_id, symbol, horizon, "
            "issue_date, tau, lr_table_version, prior, raw, raw_by_source, probabilities, "
            "total_weight, top_keys, no_edge, no_edge_reasons, known_time, challenges, live, "
            "version, unit_raw_by_source) VALUES "
            "($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb, $10::jsonb, $11::jsonb, $12, "
            "$13::jsonb, $14, $15::jsonb, $16, $17::jsonb, $18, $19, $20::jsonb) "
            "ON CONFLICT (belief_id) DO NOTHING "
            "RETURNING belief_id"
        )
        async with self._pool.connection() as conn:
            found = await conn.fetchrow(
                query,
                row.belief_id,
                row.forecast_id,
                row.symbol,
                row.horizon,
                row.issue_date,
                row.tau,
                row.lr_table_version,
                json.dumps(row.prior),
                json.dumps(row.raw),
                json.dumps(row.raw_by_source),
                json.dumps(row.probabilities),
                row.total_weight,
                json.dumps(row.top_keys),
                row.no_edge,
                json.dumps(row.no_edge_reasons),
                row.known_time,
                json.dumps(row.challenges),
                row.live,
                row.version,
                None if row.unit_raw_by_source is None else json.dumps(row.unit_raw_by_source),
            )
        return found is not None

    async def resolved_beliefs(self, as_of: date) -> list[ResolvedBeliefRow]:
        """Beliefs whose forecast has resolved on or before `as_of`, with the realised scenario.
        Only resolved outcomes feed reliability and tempering, so the fit never sees the future."""
        query = (
            "SELECT b.symbol, b.horizon, f.maturity_date, f.realised_scenario, b.tau, b.prior, "
            "b.raw, b.raw_by_source, b.unit_raw_by_source, b.probabilities, b.no_edge "
            "FROM ledger.belief_versions b "
            "JOIN ledger.forecasts f ON f.forecast_id = b.forecast_id "
            "WHERE f.status = 'resolved' AND f.maturity_date <= $1 AND NOT b.live "
            "ORDER BY f.maturity_date, b.symbol, b.horizon"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, as_of)
        return [
            ResolvedBeliefRow(
                symbol=row["symbol"],
                horizon=row["horizon"],
                maturity_date=row["maturity_date"],
                realised_scenario=row["realised_scenario"],
                tau=float(row["tau"]),
                prior={k: float(v) for k, v in _json(row["prior"]).items()},
                raw={k: float(v) for k, v in _json(row["raw"]).items()},
                raw_by_source={
                    src: {k: float(v) for k, v in parts.items()}
                    for src, parts in _json(row["raw_by_source"]).items()
                },
                unit_raw_by_source={
                    src: {k: float(v) for k, v in parts.items()}
                    for src, parts in (_json(row["unit_raw_by_source"]) or {}).items()
                },
                probabilities={k: float(v) for k, v in _json(row["probabilities"]).items()},
                no_edge=bool(row["no_edge"]),
            )
            for row in rows
        ]

    async def save_regime_check(
        self, as_of: date, regime: str, mismatched: dict[int, tuple[str, ...]]
    ) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ledger.regime_checks (as_of, regime, mismatched) "
                "VALUES ($1, $2, $3::jsonb) ON CONFLICT (as_of) DO NOTHING",
                as_of,
                regime,
                json.dumps({str(h): list(keys) for h, keys in sorted(mismatched.items())}),
            )

    async def latest_regime_check(self, as_of: date | None = None) -> dict[int, tuple[str, ...]]:
        """The keys cut by the newest check made on or before `as_of`, by horizon."""
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                "SELECT mismatched FROM ledger.regime_checks "
                "WHERE $1::date IS NULL OR as_of <= $1 ORDER BY as_of DESC LIMIT 1",
                as_of,
            )
        if row is None:
            return {}
        return {int(h): tuple(keys) for h, keys in _json(row["mismatched"]).items()}

    async def save_reliability(
        self, as_of: date, weights: dict[tuple[str, int], float], counts: dict[tuple[str, int], int]
    ) -> None:
        query = (
            "INSERT INTO ledger.reliability (as_of, source, horizon, weight, n_resolved) "
            "VALUES ($1, $2, $3, $4, $5) ON CONFLICT (as_of, source, horizon) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [
                    (as_of, source, horizon, weight, counts[(source, horizon)])
                    for (source, horizon), weight in sorted(weights.items())
                ],
            )

    async def save_tempering(
        self, as_of: date, taus: dict[int, float], counts: dict[int, int]
    ) -> None:
        query = (
            "INSERT INTO ledger.tempering (as_of, horizon, tau, n_resolved) "
            "VALUES ($1, $2, $3, $4) "
            "ON CONFLICT (as_of, horizon) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [(as_of, horizon, tau, counts[horizon]) for horizon, tau in sorted(taus.items())],
            )

    async def latest_beliefs(self, symbol: str | None = None) -> list[dict[str, Any]]:
        """The most recent belief for each (symbol, horizon); optionally for one symbol."""
        where = "WHERE symbol = $1" if symbol else ""
        query = (
            "SELECT DISTINCT ON (symbol, horizon) symbol, horizon, issue_date, tau, prior, "
            "probabilities, total_weight, top_keys, no_edge, no_edge_reasons, challenges "
            f"FROM ledger.belief_versions {where} "
            "ORDER BY symbol, horizon, issue_date DESC, known_time DESC"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol) if symbol else await conn.fetch(query)
        return [
            {
                "symbol": row["symbol"],
                "horizon": row["horizon"],
                "issue_date": row["issue_date"],
                "probabilities": {k: float(v) for k, v in _json(row["probabilities"]).items()},
                "prior": {k: float(v) for k, v in _json(row["prior"]).items()},
                "total_weight": float(row["total_weight"]),
                "top_keys": _json(row["top_keys"]),
                "no_edge": bool(row["no_edge"]),
                "no_edge_reasons": _json(row["no_edge_reasons"]),
                "challenges": _json(row["challenges"]),
            }
            for row in rows
        ]

    async def recent_evidence(self, symbol: str, since: date) -> list[EvidenceRow]:
        query = (
            "SELECT evidence_id, symbol, evidence_key, evidence_type, strength, source, "
            "cluster_id, valid_date, known_time, half_life_sessions FROM ledger.evidence "
            "WHERE symbol = $1 AND valid_date >= $2 ORDER BY valid_date DESC, evidence_key"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol, since)
        return [EvidenceRow(**dict(row)) for row in rows]

    # --- belief engine: configuration, ledger rebuild, projections ---

    async def latest_lr_rows(self, as_of: date | None = None) -> list[LRRow]:
        """Every row of the newest likelihood-ratio table fitted on or before `as_of` (default:
        the newest of all). Passing a date reproduces the table a past run used."""
        query = (
            "SELECT table_version, evidence_key, horizon, scenario, lr, n_obs, fitted_through "
            "FROM ledger.lr_tables WHERE table_version = ("
            "SELECT table_version FROM ledger.lr_tables WHERE ($1::date IS NULL OR "
            "fitted_through <= $1) ORDER BY fitted_through DESC, "
            "table_version DESC LIMIT 1) ORDER BY evidence_key, horizon, scenario"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, as_of)
        return [LRRow(**dict(row)) for row in rows]

    async def latest_reliability(self, as_of: date | None = None) -> dict[tuple[str, int], float]:
        query = (
            "SELECT source, horizon, weight FROM ledger.reliability WHERE as_of = "
            "(SELECT max(as_of) FROM ledger.reliability WHERE $1::date IS NULL OR as_of <= $1)"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, as_of)
        return {(r["source"], int(r["horizon"])): float(r["weight"]) for r in rows}

    async def latest_tempering(self, as_of: date | None = None) -> dict[int, float]:
        query = (
            "SELECT horizon, tau FROM ledger.tempering WHERE as_of = "
            "(SELECT max(as_of) FROM ledger.tempering WHERE $1::date IS NULL OR as_of <= $1)"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, as_of)
        return {int(r["horizon"]): float(r["tau"]) for r in rows}

    async def evidence_since(self, since: date) -> list[EvidenceRow]:
        """All evidence valid on or after `since`, for rebuilding the engine's state."""
        query = (
            "SELECT evidence_id, symbol, evidence_key, evidence_type, strength, source, "
            "cluster_id, valid_date, known_time, half_life_sessions FROM ledger.evidence "
            "WHERE valid_date >= $1 ORDER BY known_time, evidence_id"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, since)
        return [EvidenceRow(**dict(row)) for row in rows]

    async def insert_challenges(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        query = (
            "INSERT INTO ledger.challenges (challenge_id, symbol, as_of, check_name, action, "
            "target_keys, factor, rationale, raised_at) VALUES "
            "($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9) ON CONFLICT (challenge_id) DO NOTHING"
        )
        async with self._pool.connection() as conn:
            await conn.executemany(
                query,
                [
                    (
                        r["challenge_id"],
                        r["symbol"],
                        r["as_of"],
                        r["check_name"],
                        r["action"],
                        json.dumps(r["target_keys"]),
                        r.get("factor"),
                        r.get("rationale", ""),
                        r["raised_at"],
                    )
                    for r in rows
                ],
            )

    async def upsert_belief_state(self, row: dict[str, Any]) -> None:
        """The projection's current belief for one (symbol, horizon)."""
        query = (
            "INSERT INTO projection.belief_state_current (symbol, horizon, as_of, probabilities, "
            "total_weight, top_keys, no_edge, no_edge_reasons, lr_table_version, tau, version, "
            "computed_at) VALUES ($1, $2, $3, $4::jsonb, $5, $6::jsonb, $7, $8::jsonb, $9, $10, "
            "$11, $12) ON CONFLICT (symbol, horizon) DO UPDATE SET as_of = EXCLUDED.as_of, "
            "probabilities = EXCLUDED.probabilities, total_weight = EXCLUDED.total_weight, "
            "top_keys = EXCLUDED.top_keys, no_edge = EXCLUDED.no_edge, "
            "no_edge_reasons = EXCLUDED.no_edge_reasons, "
            "lr_table_version = EXCLUDED.lr_table_version, tau = EXCLUDED.tau, "
            "version = EXCLUDED.version, computed_at = EXCLUDED.computed_at"
        )
        async with self._pool.connection() as conn:
            await conn.execute(
                query,
                row["symbol"],
                row["horizon"],
                row["as_of"],
                json.dumps(row["probabilities"]),
                row["total_weight"],
                json.dumps(row["top_keys"]),
                row["no_edge"],
                json.dumps(row["no_edge_reasons"]),
                row["lr_table_version"],
                row["tau"],
                row["version"],
                row["computed_at"],
            )

    async def replace_active_evidence(self, rows: list[EvidenceRow]) -> None:
        """Make `projection.evidence_active` exactly `rows` (one transaction)."""
        async with self._pool.connection() as conn, conn.transaction():
            await conn.execute("DELETE FROM projection.evidence_active")
            if rows:
                await conn.executemany(
                    "INSERT INTO projection.evidence_active (evidence_id, symbol, evidence_key, "
                    "source, cluster_id, valid_date, known_time, half_life_sessions) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
                    [
                        (
                            r.evidence_id,
                            r.symbol,
                            r.evidence_key,
                            r.source,
                            r.cluster_id,
                            r.valid_date,
                            r.known_time,
                            r.half_life_sessions,
                        )
                        for r in rows
                    ],
                )

    async def current_belief_states(self) -> list[dict[str, Any]]:
        """The projection's current belief for every (symbol, horizon), to seed a reader."""
        query = (
            "SELECT symbol, horizon, probabilities, total_weight, top_keys, no_edge, "
            "no_edge_reasons, computed_at FROM projection.belief_state_current "
            "ORDER BY symbol, horizon"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query)
        return [
            {
                "symbol": r["symbol"],
                "horizon": int(r["horizon"]),
                "probabilities": {k: float(v) for k, v in _json(r["probabilities"]).items()},
                "total_weight": float(r["total_weight"]),
                "top_keys": _json(r["top_keys"]),
                "no_edge": bool(r["no_edge"]),
                "no_edge_reasons": _json(r["no_edge_reasons"]),
                "computed_at": r["computed_at"],
            }
            for r in rows
        ]

    async def evidence_by_id(self, evidence_id: str) -> EvidenceRow | None:
        query = (
            "SELECT evidence_id, symbol, evidence_key, evidence_type, strength, source, "
            "cluster_id, valid_date, known_time, half_life_sessions FROM ledger.evidence "
            "WHERE evidence_id = $1"
        )
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(query, evidence_id)
        return EvidenceRow(**dict(row)) if row is not None else None

    async def lr_observations(self, keys: list[str], horizon: int) -> dict[str, int]:
        """For each evidence key, how many past cases the newest fitted table has behind it at
        `horizon`. A key missing from the result had too few cases to be used (its ratio is 1)."""
        if not keys:
            return {}
        query = (
            "SELECT DISTINCT evidence_key, n_obs FROM ledger.lr_tables WHERE table_version = ("
            "SELECT table_version FROM ledger.lr_tables ORDER BY fitted_through DESC, "
            "table_version DESC LIMIT 1) AND horizon = $1 AND evidence_key = ANY($2::text[])"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, horizon, keys)
        return {str(r["evidence_key"]): int(r["n_obs"]) for r in rows}

    async def reliability_history(self) -> list[dict[str, Any]]:
        """Every day's fitted trust weight per source and horizon, oldest first."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT as_of, source, horizon, weight, n_resolved FROM ledger.reliability "
                "ORDER BY as_of, source, horizon"
            )
        return [dict(r) for r in rows]

    async def reliability_snapshot(self) -> dict[str, Any]:
        """The newest fitted source reliability and tempering, with how many resolved beliefs each
        was fitted on, for the calibration page (E-34)."""
        async with self._pool.connection() as conn:
            sources = await conn.fetch(
                "SELECT as_of, source, horizon, weight, n_resolved FROM ledger.reliability "
                "WHERE as_of = (SELECT max(as_of) FROM ledger.reliability) ORDER BY source, horizon"
            )
            taus = await conn.fetch(
                "SELECT horizon, tau, n_resolved FROM ledger.tempering "
                "WHERE as_of = (SELECT max(as_of) FROM ledger.tempering) ORDER BY horizon"
            )
        return {
            "as_of": sources[0]["as_of"] if sources else None,
            "sources": [
                {
                    "source": r["source"],
                    "horizon": int(r["horizon"]),
                    "weight": float(r["weight"]),
                    "n_resolved": int(r["n_resolved"]),
                }
                for r in sources
            ],
            "tempering": [
                {
                    "horizon": int(r["horizon"]),
                    "tau": float(r["tau"]),
                    "n_resolved": int(r["n_resolved"]),
                }
                for r in taus
            ],
        }
