import pytest
from stocksense_quant.evaluation import (
    HorizonReport,
    ModelRun,
    _summarise,
    render_calibration_markdown,
)
from stocksense_quant.metrics import ForecastScore
from stocksense_quant.promotion import PromotionDecision
from stocksense_quant.walk_forward import WalkForwardResult


def _run(model: str, crps: float, cov80: float) -> ModelRun:
    return ModelRun(
        model=model,
        horizon=5,
        issued=100,
        coverage={"50": 0.5, "80": cov80, "90": 0.9},
        mean_crps=crps,
        mean_width_80=0.04,
    )


def test_summarise_rejects_a_model_that_issued_nothing() -> None:
    with pytest.raises(ValueError, match="issued no forecasts"):
        _summarise("empty", 5, WalkForwardResult(issued=0, scores=()))


def test_summarise_pools_coverage_and_crps_from_scores() -> None:
    hit = ForecastScore(
        outcome=0.0,
        crps=0.2,
        pinball={},
        hits={"50": True, "80": True, "90": True},
        widths={"50": 0.02, "80": 0.05, "90": 0.08},
    )
    miss = ForecastScore(
        outcome=0.3,
        crps=0.4,
        pinball={},
        hits={"50": False, "80": False, "90": True},
        widths={"50": 0.02, "80": 0.05, "90": 0.08},
    )
    run = _summarise("m", 5, WalkForwardResult(issued=2, scores=(hit, miss)))
    assert run.coverage == {"50": 0.5, "80": 0.5, "90": 1.0}
    assert run.mean_crps == pytest.approx(0.3)
    assert run.mean_width_80 == pytest.approx(0.05)


def test_render_marks_a_blocked_primary_and_names_the_champion() -> None:
    champion = _run("ewma_normal", crps=0.010, cov80=0.80)
    primary = _run("gbm_quantile_v1", crps=0.012, cov80=0.78)
    report = HorizonReport(
        horizon=5,
        runs=(champion, primary),
        champion=champion,
        primary=primary,
        decision=PromotionDecision(
            promote=False, reasons=("CRPS 0.012000 worse than champion 0.010000",)
        ),
    )
    text = render_calibration_markdown(
        [report],
        title="T",
        symbols=3,
        first_bar="2025-01-01",
        last_bar="2025-12-31",
        min_history=100,
    )
    assert "Champion (best baseline by CRPS): **ewma_normal**." in text
    assert "**keep champion**" in text
    assert "- blocked: CRPS 0.012000 worse than champion 0.010000" in text
    assert "| ewma_normal | 100 | 0.500 | 0.800 | 0.900 | 0.010000 | 0.040000 |" in text
