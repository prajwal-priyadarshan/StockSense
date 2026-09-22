"""Precision harness for the entity linker (ENHANCEMENT_PLAN.md §5.4).

Runs nlp.entity_linker.link_article over backend/tests/fixtures/entity_linking_gold.json
and reports precision on PRIMARY mentions - the metric §5.4 sets a >=0.90 target
for, since a mislinked article puts the wrong stock in a basket while a missed
one only costs one signal.

The shipped fixture is a 50-example SYNTHETIC starter set (see its "_note"
field) covering every ambiguity trap named in §5.2, not the 200 hand-labeled
real articles the plan calls for - treat this script's output as "does the
linker work at all", not as the final go/no-go number. Point --fixture at a
larger, independently-labeled file once one exists.

Usage: python -m scripts.validate_entity_linking [--fixture PATH] [--verbose]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from database import SessionLocal
from nlp.entity_linker import build_alias_index, link_article

_DEFAULT_FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "entity_linking_gold.json"
_PRECISION_TARGET = 0.90


def _load_fixture(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["cases"]


def run(fixture_path: Path, verbose: bool) -> int:
    cases = _load_fixture(fixture_path)

    db = SessionLocal()
    try:
        index = build_alias_index(db)
    finally:
        db.close()

    if not index.entries:
        print("No ticker aliases seeded - run seed_ticker_aliases first (e.g. start the app once).")
        return 1

    primary_tp = primary_fp = primary_fn = 0
    mention_tp = mention_fp = mention_fn = 0
    failures: list[str] = []

    for case in cases:
        predicted = link_article(case["title"], case["body"], index)
        predicted_by_ticker = {r.ticker: r for r in predicted}
        expected = case.get("expected", [])
        expected_by_ticker = {e["ticker"]: e for e in expected}

        all_tickers = set(predicted_by_ticker) | set(expected_by_ticker)
        for ticker in all_tickers:
            pred = predicted_by_ticker.get(ticker)
            exp = expected_by_ticker.get(ticker)

            pred_primary = bool(pred and pred.is_primary)
            exp_primary = bool(exp and exp["is_primary"])
            if pred_primary and exp_primary:
                primary_tp += 1
            elif pred_primary and not exp_primary:
                primary_fp += 1
                failures.append(f"[{case['id']}] predicted PRIMARY {ticker}, gold says not-primary/absent")
            elif not pred_primary and exp_primary:
                primary_fn += 1
                failures.append(f"[{case['id']}] missed PRIMARY {ticker}")

            if pred and exp:
                mention_tp += 1
            elif pred and not exp:
                mention_fp += 1
                failures.append(f"[{case['id']}] predicted {ticker} (via={pred.matched_via}), gold has no mention")
            elif exp and not pred:
                mention_fn += 1
                failures.append(f"[{case['id']}] missed mention {ticker} entirely")

    def _precision(tp: int, fp: int) -> float:
        return tp / (tp + fp) if (tp + fp) else 1.0

    def _recall(tp: int, fn: int) -> float:
        return tp / (tp + fn) if (tp + fn) else 1.0

    primary_precision = _precision(primary_tp, primary_fp)
    primary_recall = _recall(primary_tp, primary_fn)
    mention_precision = _precision(mention_tp, mention_fp)
    mention_recall = _recall(mention_tp, mention_fn)

    print(f"Fixture: {fixture_path} ({len(cases)} cases)")
    print(f"Primary-mention precision: {primary_precision:.3f}  (target >= {_PRECISION_TARGET}) "
          f"[tp={primary_tp} fp={primary_fp} fn={primary_fn}]")
    print(f"Primary-mention recall:    {primary_recall:.3f}")
    print(f"Any-mention precision:     {mention_precision:.3f}  [tp={mention_tp} fp={mention_fp} fn={mention_fn}]")
    print(f"Any-mention recall:        {mention_recall:.3f}")

    if verbose and failures:
        print("\nFailures:")
        for line in failures:
            print(f"  - {line}")

    return 0 if primary_precision >= _PRECISION_TARGET else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=_DEFAULT_FIXTURE)
    parser.add_argument("--verbose", action="store_true", help="list every mismatch")
    args = parser.parse_args()
    sys.exit(run(args.fixture, args.verbose))
