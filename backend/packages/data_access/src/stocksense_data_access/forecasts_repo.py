"""Persistence for issued and resolved forecasts (`ledger.forecasts`, PHASE-03 §6.7-6.8).

Plain types only: quantile and scenario keys are strings, so this package does not depend on the
quant package. The EOD job converts rows to and from the quant types.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from stocksense_data_access.postgres import PostgresPool


@dataclass(frozen=True)
class NewForecast:
    forecast_id: str
    symbol: str
    model: str
    horizon: int
    origin: str  # "live" or "backfill"
    issued_known_time: datetime
    issue_date: date
    maturity_date: date
    issue_close: float
    quantiles: dict[str, float]
    baseline_quantiles: dict[str, float]
    scenario_probs: dict[str, float]
    sigma_h: float


@dataclass(frozen=True)
class StoredForecast:
    forecast_id: str
    symbol: str
    model: str
    horizon: int
    issue_date: date
    maturity_date: date
    issue_close: float
    quantiles: dict[str, float]
    baseline_quantiles: dict[str, float]
    scenario_probs: dict[str, float]
    sigma_h: float


@dataclass(frozen=True)
class ResolvedRow:
    forecast_id: str
    symbol: str
    model: str
    horizon: int
    origin: str
    maturity_date: date
    covered_50: bool
    covered_80: bool
    covered_90: bool
    crps: float
    brier: float
    width_80: float


def _as_dict(value: Any) -> dict[str, Any]:
    # asyncpg returns jsonb as text unless a codec is registered; accept both.
    if isinstance(value, str):
        loaded: dict[str, Any] = json.loads(value)
        return loaded
    return dict(value)


class ForecastsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def insert_forecast(self, forecast: NewForecast) -> bool:
        """Insert an issued forecast. Returns False when the same forecast id already exists."""
        query = (
            "INSERT INTO ledger.forecasts (forecast_id, symbol, model, horizon, origin, "
            "issued_known_time, issue_date, maturity_date, issue_close, quantiles, "
            "baseline_quantiles, scenario_probs, sigma_h) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11::jsonb, $12::jsonb, $13) "
            "ON CONFLICT (forecast_id) DO NOTHING RETURNING forecast_id"
        )
        async with self._pool.connection() as conn:
            row = await conn.fetchrow(
                query,
                forecast.forecast_id,
                forecast.symbol,
                forecast.model,
                forecast.horizon,
                forecast.origin,
                forecast.issued_known_time,
                forecast.issue_date,
                forecast.maturity_date,
                forecast.issue_close,
                json.dumps(forecast.quantiles),
                json.dumps(forecast.baseline_quantiles),
                json.dumps(forecast.scenario_probs),
                forecast.sigma_h,
            )
        return row is not None

    async def open_due(self, as_of: date) -> list[StoredForecast]:
        """Unresolved forecasts whose maturity date is on or before `as_of`."""
        query = (
            "SELECT forecast_id, symbol, model, horizon, issue_date, maturity_date, issue_close, "
            "quantiles, baseline_quantiles, scenario_probs, sigma_h FROM ledger.forecasts "
            "WHERE status = 'open' AND maturity_date <= $1 ORDER BY maturity_date, forecast_id"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, as_of)
        return [_stored(row) for row in rows]

    async def mark_resolved(
        self,
        forecast_id: str,
        realised_return: float,
        realised_scenario: str,
        metrics: dict[str, Any],
        resolved_known_time: datetime,
    ) -> None:
        query = (
            "UPDATE ledger.forecasts SET status = 'resolved', realised_return = $2, "
            "realised_scenario = $3, metrics = $4::jsonb, resolved_known_time = $5 "
            "WHERE forecast_id = $1 AND status = 'open'"
        )
        async with self._pool.connection() as conn:
            await conn.execute(
                query,
                forecast_id,
                realised_return,
                realised_scenario,
                json.dumps(metrics),
                resolved_known_time,
            )

    async def resolved_rows(self) -> list[ResolvedRow]:
        """Every resolved forecast with the fields the Auditor aggregates over."""
        query = (
            "SELECT forecast_id, symbol, model, horizon, origin, maturity_date, metrics "
            "FROM ledger.forecasts WHERE status = 'resolved' ORDER BY maturity_date, forecast_id"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query)
        out: list[ResolvedRow] = []
        for row in rows:
            m = _as_dict(row["metrics"])
            out.append(
                ResolvedRow(
                    forecast_id=row["forecast_id"],
                    symbol=row["symbol"],
                    model=row["model"],
                    horizon=row["horizon"],
                    origin=row["origin"],
                    maturity_date=row["maturity_date"],
                    covered_50=bool(m["covered_50"]),
                    covered_80=bool(m["covered_80"]),
                    covered_90=bool(m["covered_90"]),
                    crps=float(m["crps"]),
                    brier=float(m["brier"]),
                    width_80=float(m["width_80"]),
                )
            )
        return out

    async def scenario_outcomes(self, model: str) -> list[tuple[int, dict[str, float], str]]:
        """(horizon, scenario probabilities, realised scenario) of every resolved forecast of one
        model."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT horizon, scenario_probs, realised_scenario FROM ledger.forecasts "
                "WHERE status = 'resolved' AND model = $1 ORDER BY maturity_date, forecast_id",
                model,
            )
        return [
            (
                int(r["horizon"]),
                {k: float(v) for k, v in _as_dict(r["scenario_probs"]).items()},
                str(r["realised_scenario"]),
            )
            for r in rows
        ]

    async def latest_for_symbol(self, symbol: str, limit: int = 20) -> list[StoredForecast]:
        query = (
            "SELECT forecast_id, symbol, model, horizon, issue_date, maturity_date, issue_close, "
            "quantiles, baseline_quantiles, scenario_probs, sigma_h FROM ledger.forecasts "
            "WHERE symbol = $1 AND status = 'open' ORDER BY issue_date DESC, horizon LIMIT $2"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol, limit)
        return [_stored(row) for row in rows]

    async def history_for_symbol(
        self, symbol: str, limit: int = 100, horizon: int | None = None
    ) -> list[dict[str, Any]]:
        """Issued forecasts, newest first, open or resolved, with the realised outcome when known.
        Live forecasts only: backfilled ones are scored but are not what the product issued."""
        query = (
            "SELECT forecast_id, model, horizon, issue_date, maturity_date, issue_close, "
            "quantiles, scenario_probs, status, realised_return, realised_scenario, metrics "
            "FROM ledger.forecasts WHERE symbol = $1 AND origin = 'live' "
            "AND ($2::int IS NULL OR horizon = $2) "
            "ORDER BY issue_date DESC, horizon, model LIMIT $3"
        )
        async with self._pool.connection() as conn:
            rows = await conn.fetch(query, symbol, horizon, limit)
        return [
            {
                "forecast_id": r["forecast_id"],
                "model": r["model"],
                "horizon": r["horizon"],
                "issue_date": r["issue_date"],
                "maturity_date": r["maturity_date"],
                "issue_close": float(r["issue_close"]),
                "quantiles": {k: float(v) for k, v in _as_dict(r["quantiles"]).items()},
                "scenario_probs": {k: float(v) for k, v in _as_dict(r["scenario_probs"]).items()},
                "status": r["status"],
                "realised_return": None
                if r["realised_return"] is None
                else float(r["realised_return"]),
                "realised_scenario": r["realised_scenario"],
                "metrics": None if r["metrics"] is None else _as_dict(r["metrics"]),
            }
            for r in rows
        ]


def _stored(row: Any) -> StoredForecast:
    return StoredForecast(
        forecast_id=row["forecast_id"],
        symbol=row["symbol"],
        model=row["model"],
        horizon=row["horizon"],
        issue_date=row["issue_date"],
        maturity_date=row["maturity_date"],
        issue_close=float(row["issue_close"]),
        quantiles={k: float(v) for k, v in _as_dict(row["quantiles"]).items()},
        baseline_quantiles={k: float(v) for k, v in _as_dict(row["baseline_quantiles"]).items()},
        scenario_probs={k: float(v) for k, v in _as_dict(row["scenario_probs"]).items()},
        sigma_h=float(row["sigma_h"]),
    )
