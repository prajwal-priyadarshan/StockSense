import json
from datetime import date
from pathlib import Path

import pytest
from stocksense_auditor.eod import EodSummary, load_production, missed_sessions, write_report


def test_production_file_must_name_an_issuable_model_for_every_horizon(tmp_path: Path) -> None:
    path = tmp_path / "production.json"
    path.write_text(json.dumps({"1": "ewma_normal", "5": "ewma_normal", "20": "gbm_quantile_v1"}))
    with pytest.raises(ValueError, match="horizon 20"):
        load_production(path)


def test_production_file_loads_when_every_horizon_is_covered(tmp_path: Path) -> None:
    path = tmp_path / "production.json"
    path.write_text(json.dumps({"1": "ewma_normal", "5": "garch_normal", "20": "random_walk"}))
    assert load_production(path) == {1: "ewma_normal", 5: "garch_normal", 20: "random_walk"}


def test_report_states_when_no_drift_was_found(tmp_path: Path) -> None:
    summary = EodSummary(as_of=date(2026, 10, 6), issued=150, resolved=0)
    path = write_report(summary, tmp_path, prefix="live")
    text = path.read_text(encoding="utf-8")
    assert path.name == "live-2026-10-06.md"
    assert "- Issued today: 150" in text
    assert "No drift signal." in text


def test_missed_sessions_are_the_trading_days_between_the_last_run_and_today() -> None:
    days = [date(2026, 11, d) for d in (24, 25, 26, 27, 28, 30)] + [date(2026, 12, 1)]
    holidays = frozenset({date(2026, 11, 24)})
    missed = missed_sessions(
        days, last_issued=date(2026, 11, 25), as_of=date(2026, 12, 1), holidays=holidays
    )
    # 28 Nov is a Saturday; 1 Dec is today's own run, not a missed one.
    assert missed == [date(2026, 11, 26), date(2026, 11, 27), date(2026, 11, 30)]


def test_nothing_is_missed_before_the_first_run_and_the_catch_up_is_capped() -> None:
    days = [date(2026, 11, d) for d in range(2, 28) if date(2026, 11, d).weekday() < 5]
    assert (
        missed_sessions(days, last_issued=None, as_of=date(2026, 12, 1), holidays=frozenset()) == []
    )
    capped = missed_sessions(
        days, last_issued=date(2026, 11, 1), as_of=date(2026, 12, 1), holidays=frozenset(), limit=3
    )
    assert capped == [date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27)]
