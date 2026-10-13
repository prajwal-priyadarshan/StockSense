"""PHASE-03 §16 (2026-10-13): MLflow logging for the calibration report. Uses a real local file
store under a tmp directory - no mocking of mlflow itself, since the whole point is that a run
actually lands on disk and can be read back."""

from __future__ import annotations

from pathlib import Path

import mlflow
from stocksense_quant.evaluation import HorizonReport, ModelRun
from stocksense_quant.promotion import PromotionDecision
from stocksense_replay.tracking import log_calibration_reports


def _report() -> HorizonReport:
    baseline = ModelRun(
        model="ewma_normal",
        horizon=5,
        issued=100,
        coverage={"50": 0.5, "80": 0.81, "90": 0.9},
        mean_crps=0.02,
        mean_width_80=0.1,
    )
    primary = ModelRun(
        model="quantile_gbm_v1",
        horizon=5,
        issued=100,
        coverage={"50": 0.48, "80": 0.76, "90": 0.88},
        mean_crps=0.025,
        mean_width_80=0.11,
    )
    return HorizonReport(
        horizon=5,
        runs=(baseline, primary),
        champion=baseline,
        primary=primary,
        decision=PromotionDecision(promote=False, reasons=("CRPS worse",)),
    )


def test_log_calibration_reports_writes_a_run_per_model(tmp_path: Path) -> None:
    tracking_uri = f"file:{tmp_path}"
    log_calibration_reports(
        [_report()],
        tracking_uri=tracking_uri,
        symbols=12,
        first_bar="2025-01-01",
        last_bar="2026-01-01",
    )

    client = mlflow.tracking.MlflowClient(tracking_uri=tracking_uri)
    experiment = client.get_experiment_by_name("stocksense-calibration")
    assert experiment is not None
    runs = client.search_runs([experiment.experiment_id])
    assert len(runs) == 2
    by_model = {run.data.tags["model"]: run for run in runs}
    assert by_model["ewma_normal"].data.metrics["mean_crps"] == 0.02
    assert by_model["quantile_gbm_v1"].data.tags["is_primary"] == "True"
    assert by_model["quantile_gbm_v1"].data.metrics["promoted"] == 0.0
    assert "promoted" not in by_model["ewma_normal"].data.metrics


def test_log_calibration_reports_swallows_an_mlflow_failure(monkeypatch) -> None:
    """A tracking failure (bad URI, server down, disk full) must never raise back into the
    calibration script. Raising directly from set_tracking_uri stands in for any such failure,
    without this test itself depending on real network retry timing."""

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("tracking backend unreachable")

    monkeypatch.setattr(mlflow, "set_tracking_uri", _boom)

    log_calibration_reports(
        [_report()],
        tracking_uri="http://127.0.0.1:1/not-a-real-server",
        symbols=1,
        first_bar="2025-01-01",
        last_bar="2025-01-02",
    )  # must not raise
