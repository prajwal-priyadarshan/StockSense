import pytest
from stocksense_quant.promotion import ModelEvaluation, decide_promotion

CHAMPION = ModelEvaluation("ewma_normal", horizon=5, coverage_80=0.82, mean_crps=0.0166)


def _candidate(**overrides: object) -> ModelEvaluation:
    fields: dict[str, object] = {
        "model": "gbm_quantile_v1",
        "horizon": 5,
        "coverage_80": 0.81,
        "mean_crps": 0.0165,
        "coverage_80_by_regime": {"calm": 0.80, "stressed": 0.79},
    }
    fields.update(overrides)
    return ModelEvaluation(**fields)  # type: ignore[arg-type]


def test_better_calibrated_and_sharper_candidate_is_promoted() -> None:
    decision = decide_promotion(_candidate(), CHAMPION)
    assert decision.promote is True
    assert decision.reasons == ()


def test_deliberately_worse_candidate_is_blocked_on_crps() -> None:
    decision = decide_promotion(_candidate(mean_crps=0.0180), CHAMPION)
    assert decision.promote is False
    assert any("CRPS" in r for r in decision.reasons)


def test_miscalibrated_candidate_is_blocked_on_coverage() -> None:
    decision = decide_promotion(_candidate(coverage_80=0.60), CHAMPION)
    assert decision.promote is False
    assert any("coverage" in r for r in decision.reasons)


def test_one_breached_regime_blocks_promotion_even_if_overall_coverage_passes() -> None:
    decision = decide_promotion(
        _candidate(coverage_80_by_regime={"calm": 0.81, "stressed": 0.60}), CHAMPION
    )
    assert decision.promote is False
    assert any("stressed" in r for r in decision.reasons)


def test_gate_refuses_to_compare_different_horizons() -> None:
    with pytest.raises(ValueError):
        decide_promotion(_candidate(horizon=1), CHAMPION)
