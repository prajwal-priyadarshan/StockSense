import json
from pathlib import Path

from stocksense_replay import LedgerRow, diff_runs
from stocksense_replay.comparator import main

ROW_A = LedgerRow(
    event_id="e1", event_type="sample.created", symbol="INFY", known_time="t1", payload={"a": 1}
)
ROW_B = LedgerRow(
    event_id="e2", event_type="sample.created", symbol="TCS", known_time="t2", payload={"a": 2}
)


def test_identical_runs_have_no_differences() -> None:
    assert diff_runs([ROW_A, ROW_B], [ROW_A, ROW_B]) == []


def test_different_row_count_is_a_difference() -> None:
    diffs = diff_runs([ROW_A], [ROW_A, ROW_B])
    assert len(diffs) == 1
    assert "row count differs" in diffs[0]


def test_differing_row_is_reported_with_its_index() -> None:
    changed = LedgerRow(
        event_id="e1",
        event_type="sample.created",
        symbol="INFY",
        known_time="t1",
        payload={"a": 999},
    )
    diffs = diff_runs([ROW_A, ROW_B], [changed, ROW_B])
    assert len(diffs) == 1
    assert "row 0 differs" in diffs[0]


def _row_dict(row: LedgerRow) -> dict[str, object]:
    return {
        "event_id": row.event_id,
        "event_type": row.event_type,
        "symbol": row.symbol,
        "known_time": row.known_time,
        "payload": row.payload,
    }


def test_cli_exits_zero_on_identical_files(tmp_path: Path) -> None:
    file_a = tmp_path / "a.json"
    file_b = tmp_path / "b.json"
    file_a.write_text(json.dumps([_row_dict(ROW_A)]))
    file_b.write_text(json.dumps([_row_dict(ROW_A)]))

    assert main([str(file_a), str(file_b)]) == 0


def test_cli_exits_nonzero_on_differing_files(tmp_path: Path) -> None:
    file_a = tmp_path / "a.json"
    file_b = tmp_path / "b.json"
    file_a.write_text(json.dumps([_row_dict(ROW_A)]))
    file_b.write_text(json.dumps([_row_dict(ROW_B)]))

    assert main([str(file_a), str(file_b)]) == 1


def test_cli_requires_exactly_two_arguments() -> None:
    assert main(["only_one.json"]) == 2
