import json
from datetime import date
from pathlib import Path

import pytest
from stocksense_auditor.eod import EodSummary, load_production, write_report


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
