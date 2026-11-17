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
            "total_weight, top_keys, no_edge, no_edge_reasons, known_time, challenges) VALUES "
            "($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb, $10::jsonb, $11::jsonb, $12, "
            "$13::jsonb, $14, $15::jsonb, $16, $17::jsonb) ON CONFLICT (belief_id) DO NOTHING "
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
            )
        return found is not None

    async def resolved_beliefs(self, as_of: date) -> list[ResolvedBeliefRow]:
        """Beliefs whose forecast has resolved on or before `as_of`, with the realised scenario.
        Only resolved outcomes feed reliability and tempering, so the fit never sees the future."""
        query = (
            "SELECT b.symbol, b.horizon, f.maturity_date, f.realised_scenario, b.tau, b.prior, "
            "b.raw, b.raw_by_source, b.probabilities, b.no_edge FROM ledger.belief_versions b "
            "JOIN ledger.forecasts f ON f.forecast_id = b.forecast_id "
            "WHERE f.status = 'resolved' AND f.maturity_date <= $1 "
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
                probabilities={k: float(v) for k, v in _json(row["probabilities"]).items()},
                no_edge=bool(row["no_edge"]),
            )
            for row in rows
        ]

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
            "ORDER BY symbol, horizon, issue_date DESC"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol) if symbol else await conn.fetch(query)
        return [
            {
                "symbol": row["symbol"],
                "horizon": row["horizon"],
                "issue_date": row["issue_date"],
                "probabilities": {k: float(v) for k, v in _json(row["probabilities"]).items()},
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
