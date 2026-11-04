import math
import random
from datetime import date

import pytest
from stocksense_domain import Scenario
from stocksense_quant.forecaster import (
    forecast_id_for,
    issue_forecast,
    multiclass_brier,
    production_models,
    resolve_forecast,
)
from stocksense_quant.walk_forward import INTERVAL_LEVELS

HOLIDAYS: frozenset[date] = frozenset()


def _closes(n: int, seed: int = 0) -> list[float]:
    rng = random.Random(seed)
    price = 100.0
    out = []
    for _ in range(n):
        price *= math.exp(rng.gauss(0.0005, 0.01))
        out.append(price)
    return out


def test_forecast_id_is_deterministic_and_depends_on_every_key_field() -> None:
    d = date(2026, 10, 5)
    base = forecast_id_for("INFY", d, 5, "ewma_normal")
    assert base == forecast_id_for("INFY", d, 5, "ewma_normal")
    assert base != forecast_id_for("TCS", d, 5, "ewma_normal")
    assert base != forecast_id_for("INFY", date(2026, 10, 6), 5, "ewma_normal")
    assert base != forecast_id_for("INFY", d, 20, "ewma_normal")
    assert base != forecast_id_for("INFY", d, 5, "garch_normal")


def test_issued_quantiles_are_sorted_and_scenario_probabilities_sum_to_one() -> None:
    issued = issue_forecast("INFY", _closes(120), date(2026, 10, 5), 5, "ewma_normal", HOLIDAYS)
    values = [issued.quantiles[t] for t in sorted(issued.quantiles)]
    assert values == sorted(values)
    assert sum(issued.scenario_probs.values()) == pytest.approx(1.0)
    assert all(0.0 <= p <= 1.0 for p in issued.scenario_probs.values())
    assert issued.sigma_h > 0


def test_maturity_skips_weekends_and_holidays() -> None:
    # 2026-10-02 is a Friday. Five sessions later, with 2026-10-05 a holiday, lands on Oct 12.
    holidays = frozenset({date(2026, 10, 5)})
    issued = issue_forecast("INFY", _closes(120), date(2026, 10, 2), 2, "ewma_normal", holidays)
    assert issued.maturity_date == date(2026, 10, 7)


def test_baseline_quantiles_are_always_recorded_alongside_the_model() -> None:
    issued = issue_forecast("INFY", _closes(120), date(2026, 10, 5), 1, "garch_normal", HOLIDAYS)
    assert set(issued.baseline_quantiles) == set(issued.quantiles)


def test_unknown_or_unissuable_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="cannot be issued in-process"):
        issue_forecast("INFY", _closes(120), date(2026, 10, 5), 5, "gbm_quantile_v1", HOLIDAYS)
    assert "gbm_quantile_v1" not in production_models()


def test_multiclass_brier_matches_a_hand_worked_example() -> None:
    probs = {Scenario.RERATE: 0.2, Scenario.RANGE: 0.5, Scenario.DERATE: 0.3}
    # Realised scenario is RANGE: (0.2)^2 + (0.5 - 1)^2 + (0.3)^2 = 0.04 + 0.25 + 0.09
    assert multiclass_brier(probs, Scenario.RANGE) == pytest.approx(0.38)


def test_resolve_scores_a_known_outcome() -> None:
    issued = issue_forecast("INFY", _closes(120), date(2026, 10, 5), 5, "ewma_normal", HOLIDAYS)
    resolved = resolve_forecast(issued, maturity_close=issued.issue_close)  # flat: return 0
    assert resolved.realised_return == pytest.approx(0.0)
    assert resolved.realised_scenario is Scenario.RANGE
    assert resolved.log_score == pytest.approx(-math.log(issued.scenario_probs[Scenario.RANGE]))
    assert set(resolved.score.hits) == set(INTERVAL_LEVELS)


def test_resolve_realised_return_is_the_log_ratio_of_closes() -> None:
    issued = issue_forecast("INFY", _closes(120), date(2026, 10, 5), 5, "ewma_normal", HOLIDAYS)
    resolved = resolve_forecast(issued, maturity_close=issued.issue_close * 1.10)
    assert resolved.realised_return == pytest.approx(math.log(1.10))
    assert resolved.realised_scenario is Scenario.RERATE
