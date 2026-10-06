"""GET /v1/calibration - rolling and all-history calibration of every model against its resolved
forecasts (PHASE-03 §6.11). Computed from the ledger on each request; cache it once the ledger
is large enough for that to matter."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from stocksense_data_access.forecasts_repo import ResolvedRow
from stocksense_quant.auditor import ALL_HISTORY, ResolvedRecord, rolling_summaries
from stocksense_schemas import CalibrationResponse, CalibrationWindowModel

router = APIRouter()
WINDOWS: tuple[int, ...] = (20, 60, 250, ALL_HISTORY)


def calibration_windows(rows: list[ResolvedRow]) -> list[dict[str, Any]]:
    """Rolling and all-history calibration per (model, horizon), as plain dicts for reuse."""
    records = [
        ResolvedRecord(
            model=row.model,
            horizon=row.horizon,
            maturity_date=row.maturity_date,
            hits={"50": row.covered_50, "80": row.covered_80, "90": row.covered_90},
            crps=row.crps,
            brier=row.brier,
            width_80=row.width_80,
        )
        for row in rows
    ]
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


@router.get("/calibration", response_model=CalibrationResponse)
async def get_calibration(request: Request) -> CalibrationResponse:
    state = request.app.state.app_state
    rows = await state.forecasts_repo.resolved_rows()
    return CalibrationResponse(
        resolved_forecasts=len(rows),
        windows=[CalibrationWindowModel(**window) for window in calibration_windows(rows)],
    )
