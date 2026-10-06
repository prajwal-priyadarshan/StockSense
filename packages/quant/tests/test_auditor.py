from datetime import date, timedelta

import pytest
from stocksense_quant.auditor import (
    ResolvedRecord,
    detect_coverage_drift,
    rolling_summaries,
    summarise,
)


def _record(i: int, hit80: bool, model: str = "ewma_normal", horizon: int = 5) -> ResolvedRecord:
    return ResolvedRecord(
        model=model,
        horizon=horizon,
        maturity_date=date(2026, 1, 1) + timedelta(days=i),
        hits={"50": hit80, "80": hit80, "90": True},
        crps=0.01,
        brier=0.5,
        width_80=0.04,
    )


def test_summarise_reports_empirical_coverage_and_means() -> None:
    records = [_record(0, True), _record(1, True), _record(2, True), _record(3, False)]
    summary = summarise(records)
    assert summary.n == 4
    assert summary.coverage["80"] == pytest.approx(0.75)
    assert summary.coverage["90"] == pytest.approx(1.0)
    assert summary.mean_crps == pytest.approx(0.01)
    assert summary.mean_brier == pytest.approx(0.5)


def test_summarise_refuses_an_empty_group() -> None:
    with pytest.raises(ValueError, match="zero records"):
        summarise([])


def test_rolling_window_uses_only_the_most_recent_forecasts() -> None:
    records = [_record(i, hit80=(i >= 10)) for i in range(20)]  # first 10 miss, last 10 hit
    summaries = rolling_summaries(records, windows=(10,))
    assert summaries[("ewma_normal", 5, 10)].coverage["80"] == pytest.approx(1.0)


def test_drift_is_raised_only_after_consecutive_windows_breach() -> None:
    breach = [_record(i, hit80=False) for i in range(180)]  # 3 windows of 60 at 0% coverage
    signals = detect_coverage_drift(breach)
    assert len(signals) == 1
    assert signals[0].model == "ewma_normal"
    assert signals[0].coverage == pytest.approx(0.0)


def test_no_drift_when_coverage_is_within_tolerance() -> None:
    healthy = [_record(i, hit80=(i % 5 != 0)) for i in range(180)]  # 80% coverage
    assert detect_coverage_drift(healthy) == []


def test_no_drift_when_the_latest_window_is_healthy() -> None:
    # Two old windows at 0% coverage, then a recent window at 80%: the breach is not persistent.
    recovering = [_record(i, hit80=(i >= 120 and i % 5 != 0)) for i in range(180)]
    assert detect_coverage_drift(recovering) == []


def test_no_drift_signal_below_the_minimum_history() -> None:
    assert detect_coverage_drift([_record(i, hit80=False) for i in range(100)]) == []


def _session_record(session: int, _symbol: int, hit80: bool) -> ResolvedRecord:
    """Several symbols resolve on the same maturity session, as they do in production."""
    return ResolvedRecord(
        model="ewma_normal",
        horizon=5,
        maturity_date=date(2026, 1, 1) + timedelta(days=session),
        hits={"50": hit80, "80": hit80, "90": True},
        crps=0.01,
        brier=0.5,
        width_80=0.04,
    )


def test_rolling_window_counts_sessions_not_forecasts() -> None:
    records = [_session_record(s, sym, hit80=True) for s in range(10) for sym in range(50)]
    summaries = rolling_summaries(records, windows=(3,))
    # Three sessions of 50 symbols each, not three forecasts.
    assert summaries[("ewma_normal", 5, 3)].n == 150


def test_drift_window_counts_sessions_so_one_busy_day_is_not_three_windows() -> None:
    # 60 sessions of 50 symbols each, all breaching: one window of sessions, not 3000 windows.
    breach = [_session_record(s, sym, hit80=False) for s in range(60) for sym in range(50)]
    assert detect_coverage_drift(breach) == []  # needs 3 windows of 60 sessions = 180 sessions
    persistent = [_session_record(s, sym, hit80=False) for s in range(180) for sym in range(50)]
    assert len(detect_coverage_drift(persistent)) == 1
