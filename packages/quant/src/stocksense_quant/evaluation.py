"""Head-to-head walk-forward evaluation of the primary model against the baselines (PHASE-03
§6.10 and §9). Every model is scored on the same issue dates and the same realised outcomes, so
the coverage and CRPS numbers are directly comparable.

The primary model is the gradient-boosted quantile model. Its champion is the best baseline by
mean CRPS on that horizon, and the promotion gate (`promotion.decide_promotion`) decides whether
the primary would replace it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from stocksense_quant.metrics import ForecastScore
from stocksense_quant.promotion import ModelEvaluation, PromotionDecision, decide_promotion
from stocksense_quant.quantile_gbm import MODEL_VERSION as GBM_VERSION
from stocksense_quant.quantile_gbm import walk_forward_gbm
from stocksense_quant.walk_forward import (
    DEFAULT_TAUS,
    INTERVAL_LEVELS,
    Forecaster,
    WalkForwardResult,
    ewma_normal_forecaster,
    garch_normal_forecaster,
    random_walk_forecaster,
    run_walk_forward,
)

BASELINES: Mapping[str, Forecaster] = {
    "random_walk": random_walk_forecaster,
    "ewma_normal": ewma_normal_forecaster,
    "garch_normal": garch_normal_forecaster,
}
PRIMARY = GBM_VERSION


@dataclass(frozen=True)
class ModelRun:
    model: str
    horizon: int
    issued: int
    coverage: Mapping[str, float]
    mean_crps: float
    mean_width_80: float

    def as_evaluation(self) -> ModelEvaluation:
        return ModelEvaluation(
            model=self.model,
            horizon=self.horizon,
            coverage_80=self.coverage["80"],
            mean_crps=self.mean_crps,
        )


@dataclass(frozen=True)
class HorizonReport:
    horizon: int
    runs: tuple[ModelRun, ...]
    champion: ModelRun
    primary: ModelRun
    decision: PromotionDecision


def _summarise(model: str, horizon: int, result: WalkForwardResult) -> ModelRun:
    if result.issued == 0:
        raise ValueError(f"{model} issued no forecasts at horizon {horizon}")
    coverage = {label: result.coverage(label) for label in INTERVAL_LEVELS}
    mean_width = sum(s.widths["80"] for s in result.scores) / result.issued
    return ModelRun(
        model=model,
        horizon=horizon,
        issued=result.issued,
        coverage=coverage,
        mean_crps=result.mean_crps(),
        mean_width_80=mean_width,
    )


def evaluate_baselines(
    series: Mapping[str, Sequence[float]],
    horizon: int,
    *,
    min_history: int,
    taus: Sequence[float] = DEFAULT_TAUS,
) -> list[ModelRun]:
    """Walk-forward every baseline over every symbol, pooling the scores per model."""
    runs: list[ModelRun] = []
    for name, forecaster in BASELINES.items():
        pooled: list[ForecastScore] = []
        issued = 0
        for closes in series.values():
            result = run_walk_forward(
                closes, horizon, forecaster, min_history=min_history, taus=taus
            )
            pooled.extend(result.scores)
            issued += result.issued
        runs.append(_summarise(name, horizon, WalkForwardResult(issued, tuple(pooled))))
    return runs


def evaluate_horizon(
    series: Mapping[str, Sequence[float]],
    horizon: int,
    *,
    min_history: int = 100,
    refit_every: int = 25,
    taus: Sequence[float] = DEFAULT_TAUS,
) -> HorizonReport:
    baselines = evaluate_baselines(series, horizon, min_history=min_history, taus=taus)
    gbm = walk_forward_gbm(
        series, horizon, min_history=min_history, refit_every=refit_every, taus=taus
    )
    primary = _summarise(PRIMARY, horizon, gbm)
    champion = min(baselines, key=lambda run: run.mean_crps)
    decision = decide_promotion(primary.as_evaluation(), champion.as_evaluation())
    return HorizonReport(
        horizon=horizon,
        runs=(*baselines, primary),
        champion=champion,
        primary=primary,
        decision=decision,
    )


def render_calibration_markdown(
    reports: Sequence[HorizonReport],
    *,
    title: str,
    symbols: int,
    first_bar: str,
    last_bar: str,
    min_history: int,
) -> str:
    """Human-readable calibration report. Every number comes from the walk-forward run above;
    nothing is hand-edited."""
    lines = [
        f"# {title}",
        "",
        f"- Symbols: {symbols}",
        f"- Daily bars: {first_bar} to {last_bar}",
        f"- Minimum history before the first issue date: {min_history} sessions",
        "- Outcome: h-session log return from the close at the issue date.",
        "- Intervals: nominal 50%, 80% and 90% from the quantile levels shown in the model.",
        "",
    ]
    for report in reports:
        lines += [
            f"## Horizon {report.horizon} session(s)",
            "",
            "| Model | Issued | Cov 50% | Cov 80% | Cov 90% | Mean CRPS | Mean width 80% |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for run in report.runs:
            lines.append(
                f"| {run.model} | {run.issued} | {run.coverage['50']:.3f} | "
                f"{run.coverage['80']:.3f} | {run.coverage['90']:.3f} | "
                f"{run.mean_crps:.6f} | {run.mean_width_80:.6f} |"
            )
        verdict = "promote" if report.decision.promote else "keep champion"
        lines += [
            "",
            f"Champion (best baseline by CRPS): **{report.champion.model}**.",
            f"Promotion gate for `{report.primary.model}`: **{verdict}**.",
        ]
        for reason in report.decision.reasons:
            lines.append(f"- blocked: {reason}")
        lines.append("")
    return "\n".join(lines)
