"""GET /v1/calibration - rolling and all-history calibration of every model against its resolved
forecasts (PHASE-03 §6.11). Computed from the ledger on each request; cache it once the ledger
is large enough for that to matter.

PHASE-03 §16 (2026-10-13): each computation also sets Prometheus gauges (by model, horizon and
window) for the Grafana calibration dashboard (infra/grafana/dashboards/calibration.json). Only
the all-history window is published as a gauge, since Grafana would otherwise show several
overlapping series per (model, horizon) with no way to tell which window a line belongs to.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Request
from stocksense_data_access.forecasts_repo import ResolvedRow
from stocksense_observability import gauge
from stocksense_quant.auditor import (
    ALL_HISTORY,
    ResolvedRecord,
    paired_summaries,
    reliability_bins,
    rolling_summaries,
)
from stocksense_schemas import (
    CalibrationComparisonModel,
    CalibrationResponse,
    CalibrationWindowModel,
    ReliabilityBinModel,
    ReliabilityResponse,
    TrackRecordResponse,
    TrustPoint,
)

router = APIRouter()
WINDOWS: tuple[int, ...] = (20, 60, 250, ALL_HISTORY)
BELIEF_MODEL = "belief_v1"

_LABELS = ["model", "horizon"]
coverage_50_ratio = gauge("calibration_coverage_50_ratio", "50% CI coverage, all-history", _LABELS)
coverage_80_ratio = gauge("calibration_coverage_80_ratio", "80% CI coverage, all-history", _LABELS)
coverage_90_ratio = gauge("calibration_coverage_90_ratio", "90% CI coverage, all-history", _LABELS)
mean_crps = gauge("calibration_mean_crps", "mean CRPS, all-history", _LABELS)
mean_brier = gauge("calibration_mean_brier", "mean Brier score, all-history", _LABELS)
resolved_forecasts_count = gauge(
    "calibration_resolved_forecasts", "resolved forecasts behind the calibration report"
)


def _records(rows: list[ResolvedRow]) -> list[ResolvedRecord]:
    return [
        ResolvedRecord(
            model=row.model,
            horizon=row.horizon,
            maturity_date=row.maturity_date,
            hits={"50": row.covered_50, "80": row.covered_80, "90": row.covered_90},
            crps=row.crps,
            brier=row.brier,
            width_80=row.width_80,
            symbol=row.symbol,
        )
        for row in rows
    ]


def calibration_comparisons(rows: list[ResolvedRow]) -> list[CalibrationComparisonModel]:
    """The belief against every other model, on identical forecasts only."""
    return [
        CalibrationComparisonModel(
            baseline=c.baseline,
            horizon=c.horizon,
            window=c.window,
            n=c.n,
            sessions=c.sessions,
            belief_brier=c.model_brier,
            baseline_brier=c.baseline_brier,
            difference=c.difference,
            sessions_better=c.sessions_better,
        )
        for c in paired_summaries(_records(rows), BELIEF_MODEL, WINDOWS)
    ]


def calibration_windows(rows: list[ResolvedRow]) -> list[dict[str, Any]]:
    """Rolling and all-history calibration per (model, horizon), as plain dicts for reuse."""
    records = _records(rows)
    summaries = rolling_summaries(records, WINDOWS) if records else {}
    return [
        {
            "model": model,
            "horizon": horizon,
            "window": window,
            "n": group.n,
            "coverage_50": group.coverage["50"],
            "coverage_80": group.coverage["80"],
            "coverage_90": group.coverage["90"],
            "mean_crps": group.mean_crps,
            "mean_brier": group.mean_brier,
        }
        for (model, horizon, window), group in sorted(summaries.items())
    ]


def _publish_gauges(windows: list[dict[str, Any]], resolved_forecasts: int) -> None:
    resolved_forecasts_count.set(resolved_forecasts)
    for window in windows:
        if window["window"] != ALL_HISTORY:
            continue
        labels = {"model": window["model"], "horizon": str(window["horizon"])}
        coverage_50_ratio.labels(**labels).set(window["coverage_50"])
        coverage_80_ratio.labels(**labels).set(window["coverage_80"])
        coverage_90_ratio.labels(**labels).set(window["coverage_90"])
        mean_crps.labels(**labels).set(window["mean_crps"])
        mean_brier.labels(**labels).set(window["mean_brier"])


@router.get("/calibration", response_model=CalibrationResponse)
async def get_calibration(request: Request) -> CalibrationResponse:
    state = request.app.state.app_state
    rows = await state.forecasts_repo.resolved_rows()
    windows = calibration_windows(rows)
    _publish_gauges(windows, len(rows))
    return CalibrationResponse(
        resolved_forecasts=len(rows),
        windows=[CalibrationWindowModel(**window) for window in windows],
        comparisons=calibration_comparisons(rows),
    )


@router.get("/track-record", response_model=TrackRecordResponse)
async def get_track_record(request: Request) -> TrackRecordResponse:
    """How trust in each evidence source has moved, and how the beliefs' stated chances compare
    with what happened."""
    state = request.app.state.app_state
    history = await state.beliefs_repo.reliability_history()
    bins = reliability_bins(await state.forecasts_repo.scenario_outcomes(BELIEF_MODEL))
    return TrackRecordResponse(
        trust=[TrustPoint(**row) for row in history],
        bins=[ReliabilityBinModel(**asdict(b)) for b in bins],
    )


@router.get("/reliability", response_model=ReliabilityResponse)
async def get_reliability(request: Request) -> ReliabilityResponse:
    """How much each evidence source is trusted right now, and the tempering, with the number of
    resolved beliefs behind each. Empty until the first fit."""
    snapshot = await request.app.state.app_state.beliefs_repo.reliability_snapshot()
    return ReliabilityResponse(**snapshot)
