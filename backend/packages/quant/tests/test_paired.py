from datetime import date

from stocksense_quant.auditor import ResolvedRecord, paired_summaries


def _scored(model: str, symbol: str, day: int, brier: float) -> ResolvedRecord:
    return ResolvedRecord(
        model=model,
        horizon=5,
        maturity_date=date(2026, 11, day),
        hits={"50": True, "80": True, "90": True},
        crps=0.0,
        brier=brier,
        width_80=0.1,
        symbol=symbol,
    )


def test_models_are_compared_only_on_forecasts_both_made() -> None:
    records = [
        _scored("ewma", "A", 2, 0.9),  # before the belief existed: must not count
        _scored("ewma", "A", 3, 0.5),
        _scored("ewma", "B", 3, 0.5),
        _scored("ewma", "A", 4, 0.4),
        _scored("belief_v1", "A", 3, 0.4),
        _scored("belief_v1", "B", 3, 0.4),
        _scored("belief_v1", "A", 4, 0.6),
        _scored("belief_v1", "C", 4, 0.0),  # the other model made no such forecast
    ]
    everything, latest = paired_summaries(records, "belief_v1", (10, 1))
    assert (everything.n, everything.sessions, everything.sessions_better) == (3, 2, 1)
    assert round(everything.model_brier, 4) == round(1.4 / 3, 4)
    assert round(everything.baseline_brier, 4) == round(1.4 / 3, 4)
    assert (latest.n, round(latest.difference, 4)) == (1, 0.2)
