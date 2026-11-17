"""MLflow experiment tracking for the walk-forward calibration report (PHASE-03 §6.10, §16
2026-10-13).

Local file store by default (`file:{repo_root}/replay/mlruns`) — no MLflow tracking server is
required or assumed. Set `MLFLOW_TRACKING_URI` to point this at a real server instead; `mlflow`
(the CLI/client) reads that environment variable itself, so nothing here needs to re-plumb it.

Tracking is informational only: it does not replace or affect the promotion gate
(`stocksense_quant.promotion.decide_promotion`), which still reads and writes
`replay/models/production.json` exactly as before. A tracking failure (disk full, a misconfigured
remote URI, a server that is down) must never fail the calibration run itself, so every MLflow
call here is wrapped and logged rather than allowed to raise.
"""

from __future__ import annotations

import logging
from pathlib import Path

import mlflow
from stocksense_quant.evaluation import HorizonReport

logger = logging.getLogger(__name__)

EXPERIMENT_NAME = "stocksense-calibration"
DEFAULT_TRACKING_DIR = Path(__file__).resolve().parent.parent.parent.parent / "replay" / "mlruns"


def default_tracking_uri() -> str:
    return f"file:{DEFAULT_TRACKING_DIR}"


def log_calibration_reports(
    reports: list[HorizonReport],
    *,
    tracking_uri: str | None = None,
    symbols: int,
    first_bar: str,
    last_bar: str,
) -> None:
    """Log one MLflow run per (model, horizon) in `reports`, plus whether each was the primary
    model and whether the promotion gate would have promoted it. Swallows any MLflow error."""
    try:
        mlflow.set_tracking_uri(tracking_uri or default_tracking_uri())
        mlflow.set_experiment(EXPERIMENT_NAME)
        for report in reports:
            for run in report.runs:
                is_primary = run.model == report.primary.model
                with mlflow.start_run(
                    run_name=f"{run.model}-h{run.horizon}",
                    tags={
                        "model": run.model,
                        "horizon": str(run.horizon),
                        "is_primary": str(is_primary),
                        "is_champion": str(run.model == report.champion.model),
                    },
                ):
                    mlflow.log_params(
                        {
                            "symbols": symbols,
                            "first_bar": first_bar,
                            "last_bar": last_bar,
                            "issued": run.issued,
                        }
                    )
                    mlflow.log_metrics(
                        {
                            "mean_crps": run.mean_crps,
                            "mean_width_80": run.mean_width_80,
                            "coverage_50": run.coverage.get("50", float("nan")),
                            "coverage_80": run.coverage.get("80", float("nan")),
                            "coverage_90": run.coverage.get("90", float("nan")),
                        }
                    )
                    if is_primary:
                        mlflow.log_metric("promoted", 1.0 if report.decision.promote else 0.0)
    except Exception:  # noqa: BLE001 - tracking must never fail the calibration run
        logger.warning("mlflow_logging_failed", exc_info=True)
