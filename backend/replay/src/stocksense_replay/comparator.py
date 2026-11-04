"""Comparator: diffs two replay runs' ledger outputs; exits non-zero on any difference
(PHASE-01 §6.10.5). This is what actually checks "replaying the sample dataset twice produces
identical ledger outputs" (acceptance criterion).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LedgerRow:
    """A comparable projection of a `ledger.events` row. Nothing captured here is allowed to
    vary between two runs of the *same* replay — if it does, that's the bug this comparator
    exists to catch.
    """

    event_id: str
    event_type: str
    symbol: str | None
    known_time: str
    payload: Any


def diff_runs(run_a: list[LedgerRow], run_b: list[LedgerRow]) -> list[str]:
    """Human-readable differences between two runs; empty means they're identical."""
    if len(run_a) != len(run_b):
        return [f"row count differs: {len(run_a)} vs {len(run_b)}"]

    differences = []
    for i, (a, b) in enumerate(zip(run_a, run_b, strict=True)):
        if a != b:
            differences.append(f"row {i} differs: {a} != {b}")
    return differences


def main(argv: list[str]) -> int:
    """CLI: compare two JSON files, each a list of ledger rows shaped like `LedgerRow`."""
    if len(argv) != 2:
        print("usage: comparator.py <run_a.json> <run_b.json>", file=sys.stderr)
        return 2

    with open(argv[0]) as f:
        run_a = [LedgerRow(**row) for row in json.load(f)]
    with open(argv[1]) as f:
        run_b = [LedgerRow(**row) for row in json.load(f)]

    differences = diff_runs(run_a, run_b)
    for difference in differences:
        print(difference, file=sys.stderr)
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
