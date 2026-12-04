"""The daily run asks every analyst about every stock and stores what each said."""

import math
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from stocksense_auditor.agents_job import analyse_universe, report_row
from stocksense_auditor.beliefs import build_history

NOW = datetime(2026, 12, 4, 11, 0, tzinfo=UTC)


class _Bar:
    def __init__(self, day: int, close: float) -> None:
        self.bar_start = datetime(2024, 12, 31, 18, 30, tzinfo=UTC) + timedelta(days=day)
        self.open = close * 0.999
        self.close = close
        self.volume = 1000.0


def _histories(n: int = 200, symbols: int = 12) -> dict[str, Any]:
    out = {}
    for s in range(symbols):
        rng = random.Random(s)
        price, bars = 100.0, []
        for i in range(n):
            price *= math.exp(rng.gauss(0.0, 0.01))
            bars.append(_Bar(i, price))
        out[f"S{s:02d}"] = build_history(f"S{s:02d}", bars)
    return out


def test_every_symbol_gets_a_report_from_every_agent_for_the_day() -> None:
    histories = _histories()
    day = histories["S00"].dates[-1]
    reports = analyse_universe(day, histories)
    assert len(reports) == 12 * 6
    names = {"technical", "quant", "regime", "news", "fundamental", "flow"}
    assert {r.agent for r in reports} == names
    assert all(r.as_of == day for r in reports)
    # With nothing collected or imported, those agents say so rather than reporting a quiet day.
    unfed = {"news", "fundamental", "flow"}
    assert all(r.status == ("no_data" if r.agent in unfed else "ok") for r in reports)


def test_a_stored_row_is_plain_data_with_a_stable_identity() -> None:
    histories = _histories()
    day = histories["S00"].dates[-1]
    report = analyse_universe(day, histories)[0]
    row, again = report_row(report, NOW), report_row(report, NOW + timedelta(hours=1))
    assert row["report_id"] == again["report_id"]  # a rerun of the same analysis adds nothing
    assert (row["symbol"], row["agent"], row["as_of"]) == ("S00", "technical", day)
    assert row["known_time"] == NOW
    assert isinstance(row["evidence"], list) and isinstance(row["metrics"], dict)
    for item in row["evidence"]:
        assert isinstance(item["day"], str) and isinstance(item["sources"], list)
