import math
import random

from stocksense_quant import ewma_normal_quantiles
from stocksense_quant.walk_forward import random_walk_forecaster, run_walk_forward


def _gbm_closes(n: int, sigma: float, seed: int) -> list[float]:
    rng = random.Random(seed)
    closes = [100.0]
    for _ in range(n - 1):
        closes.append(closes[-1] * math.exp(rng.gauss(0.0, sigma)))
    return closes


def test_issue_count_matches_closed_form() -> None:
    closes = _gbm_closes(300, 0.01, seed=1)
    result = run_walk_forward(closes, horizon=5, forecaster=random_walk_forecaster, min_history=60)
    assert result.issued == len(closes) - 5 - 60


def test_forecaster_only_sees_history_before_issue_time() -> None:
    closes = _gbm_closes(120, 0.01, seed=2)
    seen: list[int] = []

    def spy(returns, horizon, taus):  # type: ignore[no-untyped-def]
        seen.append(len(returns))
        return ewma_normal_quantiles(returns, horizon, taus)

    run_walk_forward(closes, horizon=1, forecaster=spy, min_history=60)
    # The first issue is at close index 60, which has exactly 60 returns behind it.
    assert seen[0] == 60
    assert seen == list(range(60, 60 + len(seen)))


def test_ewma_normal_is_near_nominal_on_normal_returns() -> None:
    closes = _gbm_closes(1200, 0.01, seed=3)
    result = run_walk_forward(closes, horizon=1, forecaster=ewma_normal_quantiles)
    assert 0.72 <= result.coverage("80") <= 0.88
    assert 0.85 <= result.coverage("90") <= 0.95
    assert result.mean_crps() > 0.0


def test_garch_forecaster_runs_end_to_end_with_sane_coverage() -> None:
    from stocksense_quant.walk_forward import garch_normal_forecaster

    closes = _gbm_closes(360, 0.01, seed=4)
    result = run_walk_forward(
        closes, horizon=1, forecaster=garch_normal_forecaster, min_history=200
    )
    assert result.issued == len(closes) - 1 - 200
    assert 0.70 <= result.coverage("80") <= 0.90
