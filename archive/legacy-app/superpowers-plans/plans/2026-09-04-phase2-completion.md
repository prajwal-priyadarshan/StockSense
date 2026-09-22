# Phase 2 Completion (Entity Linking) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the two things keeping Phase 2 (entity linking) from being genuinely "done" per `ENHANCEMENT_PLAN.md` §5: a Postgres connection bug that currently blocks any DB-backed work, and the §5.4 validation gap (only a 50-example *synthetic* gold set exists; the spec calls for 200 hand-labeled *real* articles at ≥0.90 primary-mention precision).

**Architecture:** Fix `backend/database.py`'s URL handling so the configured Postgres connects. Build a disposable local-SQLite corpus of real, freshly-crawled market news via the existing Phase 1 ingest pipeline. Hand-label 200 of those real articles into a new gold fixture matching the existing JSON schema. Run the existing `validate_entity_linking.py` harness against it; iterate on `nlp/entity_linker.py` only if real failures surface. Promote the real fixture to be the default gold set.

**Tech Stack:** Python 3, SQLAlchemy 2.x, Alembic, SQLite (local corpus only — the shared Supabase Postgres is left untouched), pytest, the existing `httpx`/`feedparser` news crawler.

**Spec:** `ENHANCEMENT_PLAN.md` §5 (Phase 2 — Entity linking), specifically §5.4 (Validation). Executors should read §5 in full alongside this plan.

## Global Constraints

- §5.4: hand-label 200 articles (ticker + primary flag) into `backend/tests/fixtures/entity_linking_gold.json`-shaped JSON. **Target: ≥0.90 precision on primary mentions.**
- §5.2: "Primary vs mentioned" is load-bearing — only primary mentions should move a basket; mentioned ones are context. Every gold label must apply this distinction deliberately, not default everything to primary.
- Do not write test/validation data into the shared Supabase Postgres (`backend/.env`'s `DATABASE_URL`) — it is empty and unmigrated in production use today; this work uses a disposable local SQLite file instead.
- Existing behavior must not regress: `python -m scripts.validate_entity_linking` (default synthetic fixture) and the app's normal boot must keep working after every task.

---

### Task 1: Fix the Postgres `pgbouncer` connection bug

**Files:**
- Modify: `backend/database.py`
- Test: `backend/tests/test_database_url.py` (new)

**Interfaces:**
- Produces: `database.resolve_database_url(raw_url: str) -> str` — pure function, no DB I/O, used by both the module-level engine setup and the new test.

Today `settings.DATABASE_URL` is a Supabase pooler URL ending in `?pgbouncer=true`. `psycopg2` treats `pgbouncer` as an unrecognized libpq connection option and refuses to connect at all (`invalid dsn: invalid connection option "pgbouncer"`) — confirmed live against the project's own configured URL. This blocks every DB-backed task below and is a live bug regardless (any deploy using this exact pooler URL with the plain `postgresql://` driver would hit the same crash on startup).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_database_url.py
from __future__ import annotations

from database import resolve_database_url


def test_strips_pgbouncer_param_from_postgres_url():
    raw = "postgresql://user:pw@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true"
    resolved = resolve_database_url(raw)
    assert "pgbouncer" not in resolved
    assert resolved.startswith("postgresql://user:pw@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres")


def test_preserves_other_query_params():
    raw = "postgresql://user:pw@host:5432/db?sslmode=require&pgbouncer=true"
    resolved = resolve_database_url(raw)
    assert "sslmode=require" in resolved
    assert "pgbouncer" not in resolved


def test_leaves_sqlite_url_untouched():
    raw = "sqlite:///./test.db"
    assert resolve_database_url(raw) == raw
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_database_url.py -v`
Expected: FAIL with `ImportError: cannot import name 'resolve_database_url' from 'database'`

- [ ] **Step 3: Write minimal implementation**

In `backend/database.py`, add the function and route the existing `DATABASE_URL` assignment through it:

```python
from sqlalchemy.engine import make_url

def resolve_database_url(raw_url: str) -> str:
    """psycopg2 rejects pooler-hint query params like `pgbouncer=true` that
    some managed-Postgres providers (Supabase's pooler included) append to
    their connection string - they're meaningful to asyncpg-style drivers,
    not libpq. Strip them so `create_engine` can actually connect.
    """
    if not raw_url.startswith("postgresql"):
        return raw_url
    url = make_url(raw_url)
    if "pgbouncer" not in url.query:
        return raw_url
    return url.difference_update_query(["pgbouncer"]).render_as_string(hide_password=False)
```

Then change the existing line:

```python
DATABASE_URL = settings.DATABASE_URL or settings.SQLITE_URL
```

to:

```python
DATABASE_URL = resolve_database_url(settings.DATABASE_URL or settings.SQLITE_URL)
```

(Keep the function above the `VERCEL` sqlite-redirect block that already follows it — it reads `DATABASE_URL` after this line and must see the resolved value.)

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_database_url.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Confirm the real configured DB now connects**

Run:
```bash
cd backend && python -c "
from database import engine
with engine.connect() as c:
    print('connected:', c.execute(__import__('sqlalchemy').text('SELECT 1')).scalar())
"
```
Expected: `connected: 1` (previously raised `ProgrammingError: invalid dsn`).

- [ ] **Step 6: Commit**

```bash
git add backend/database.py backend/tests/test_database_url.py
git commit -m "fix: strip pgbouncer query param so psycopg2 can connect to pooled Postgres"
```

---

### Task 2: Build a disposable local corpus of real, freshly-crawled articles

**Files:**
- Create: `backend/scripts/build_validation_corpus.py` (new)

**Interfaces:**
- Consumes: `pipeline.seed.seed_stocks(db: Session) -> None`, `data.ticker_registry.seed_ticker_aliases(db: Session) -> None`, `data.ticker_registry.load_expanded_universe(db: Session) -> int`, `pipeline.news_ingest.ingest_news(source_keys: list[str] | None = None, force: bool = False) -> IngestReport`, `pipeline.entity_link_ingest.link_pending_articles(limit: int = 200) -> LinkIngestReport` (all existing, unmodified).
- Produces: a local SQLite file at `backend/scratch_phase2_corpus.db` containing real `NewsArticle` rows (title + content populated) plus their `NewsMention` predictions, and prints a summary. This file is gitignored scratch data, not committed.

This script exists so Task 3's hand-labeling has real article text to work from, without touching the shared Supabase DB (Global Constraints) and without needing to re-run this by hand every time.

- [ ] **Step 1: Write the script**

```python
# backend/scripts/build_validation_corpus.py
"""One-shot: build a local SQLite corpus of real news articles for hand-
labeling the Phase 2 entity-linking gold set (ENHANCEMENT_PLAN.md §5.4).

Runs against a disposable local SQLite file, never the shared Supabase DB -
see the plan's Global Constraints. Safe to re-run; ingest/link are both
idempotent (dedup on URL, skip-if-already-linked respectively).

Usage: python -m scripts.build_validation_corpus [--min-articles 260]
"""
from __future__ import annotations

import argparse
import os
import sys

CORPUS_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "scratch_phase2_corpus.db")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.abspath(CORPUS_DB_PATH)}"

# Imports after the env var is set, since database.py reads it at import time.
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from database import SessionLocal  # noqa: E402
from data.ticker_registry import load_expanded_universe, seed_ticker_aliases  # noqa: E402
from data.news_sources import SOURCES  # noqa: E402
from models import NewsArticle  # noqa: E402
from pipeline.entity_link_ingest import link_pending_articles  # noqa: E402
from pipeline.news_ingest import ingest_news  # noqa: E402
from pipeline.seed import seed_stocks  # noqa: E402


def main(min_articles: int) -> int:
    alembic_cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(alembic_cfg, "head")

    db = SessionLocal()
    try:
        seed_stocks(db)
        seed_ticker_aliases(db)
        added = load_expanded_universe(db)
        print(f"expanded universe: +{added} ticker(s)")
    finally:
        db.close()

    enabled_sources = [key for key, src in SOURCES.items() if src.implemented]
    report = ingest_news(source_keys=enabled_sources, force=False)
    print(f"ingest: {report}")

    link_report = link_pending_articles(limit=1000)
    print(f"link: {link_report}")

    db = SessionLocal()
    try:
        total = db.query(NewsArticle).filter(NewsArticle.content.isnot(None)).count()
    finally:
        db.close()
    print(f"articles with body text: {total}")

    if total < min_articles:
        print(
            f"WARNING: only {total} articles with body text, below the requested "
            f"{min_articles}. Re-run this script later (sources refresh over time) "
            "before hand-labeling, or lower --min-articles.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-articles", type=int, default=260)
    args = parser.parse_args()
    sys.exit(main(args.min_articles))
```

- [ ] **Step 2: Run it**

Run: `cd backend && python -m scripts.build_validation_corpus`
Expected: exits 0, prints `articles with body text: <N>` with N ≥ 260. If a source is down or blocked from this network, the script still succeeds as long as enough *other* sources deliver — Phase 1's crawler already treats each source as best-effort. If N < 260 after one run, re-run it once (sources add new items over time) before moving on.

- [ ] **Step 3: Add the scratch DB to `.gitignore`**

```bash
cd backend && grep -qxF 'scratch_phase2_corpus.db' .gitignore || echo 'scratch_phase2_corpus.db' >> .gitignore
```

- [ ] **Step 4: Commit the script (not the DB file)**

```bash
git add backend/scripts/build_validation_corpus.py backend/.gitignore
git commit -m "feat: add script to build a local real-article corpus for entity-linking validation"
```

---

### Task 3: Hand-label 200 real articles into a gold fixture

**Files:**
- Create: `backend/tests/fixtures/entity_linking_gold_real.json` (new — 200 cases)
- Create: `backend/scripts/export_corpus_for_labeling.py` (new)
- Test: `backend/tests/test_gold_fixture_schema.py` (new)

**Interfaces:**
- Consumes: the SQLite corpus built in Task 2 (`backend/scratch_phase2_corpus.db`), and the existing `NewsMention` rows already predicted into it by `link_pending_articles` (useful as a *starting hint* to review against — never trusted as ground truth, since the linker being validated is the same thing that produced them).
- Produces: `backend/tests/fixtures/entity_linking_gold_real.json` with the exact shape `{"_note": str, "cases": [{"id": str, "title": str, "body": str, "expected": [{"ticker": str, "is_primary": bool}]}]}` — same schema `validate_entity_linking.py` already reads via `_load_fixture`.

**Labeling procedure** (apply per §5.2's rules, not the linker's own predicted output):
1. Export the corpus to a reviewable JSON via `export_corpus_for_labeling.py` (below): every article's `id`, `title`, `content` (or `summary` if `content` is null), source, and the linker's own tier-1/2/3 predictions (shown only as a *hint to double-check*, flagged per-row).
2. Select 200 articles from the export favoring diversity: articles naming each of the 12 active-universe tickers, articles that hit at least one `is_ambiguous` alias ("ITC", "SBI", "Reliance", "HDFC", "ICICI", "Adani", "LT" per `ticker_registry.py`), roundup articles naming 2+ companies, and genuine negatives (financial news that names none of the tracked tickers, or only mentions an expanded-universe/non-tracked company) — do not cherry-pick only easy positives, since precision is the metric that matters (§5.4) and negatives are what most directly test false positives.
3. For each selected article, read the actual title + body text (not the linker's prediction) and independently decide: which tracked tickers (from `data/ticker_registry.py`'s `ALIAS_SEED`, expanding to whichever expanded-universe tickers the corpus surfaces) are genuinely named, and for each, `is_primary` per §5.2 — the article's actual subject(s) vs. a company merely quoted, compared against, or named in passing.
4. Write the result as one `cases[]` entry per article, `id` derived from the corpus row id (e.g. `"real-<article_id>"`), `body` set to whatever text was reviewed (content or summary), `expected` empty (`[]`) for a true negative rather than omitted.
5. Do **not** copy the linker's own prediction into `expected` — that would make the validator tautologically pass. The predictions exported in step 1 exist only so a reviewer can sanity-check disagreements, not to seed the gold labels.

- [ ] **Step 1: Write the export script**

```python
# backend/scripts/export_corpus_for_labeling.py
"""Export the local validation corpus (built by build_validation_corpus.py)
to a flat JSON file for hand-labeling into entity_linking_gold_real.json.

Includes the linker's own current predictions as a labeled hint column so a
reviewer can quickly spot-check disagreements - these are NOT ground truth
and must never be copied into the gold fixture verbatim (see the plan's
Task 3 labeling procedure).

Usage: python -m scripts.export_corpus_for_labeling [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

CORPUS_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "scratch_phase2_corpus.db")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.abspath(CORPUS_DB_PATH)}"

from database import SessionLocal  # noqa: E402
from models import NewsArticle, NewsMention, Stock  # noqa: E402

_DEFAULT_OUT = Path(__file__).resolve().parent.parent / "scratch_corpus_export.json"


def main(out_path: Path) -> int:
    db = SessionLocal()
    try:
        articles = (
            db.query(NewsArticle)
            .filter(NewsArticle.content.isnot(None))
            .order_by(NewsArticle.id.asc())
            .all()
        )
        rows = []
        for a in articles:
            mentions = (
                db.query(NewsMention, Stock.ticker)
                .join(Stock, Stock.id == NewsMention.stock_id)
                .filter(NewsMention.article_id == a.id)
                .all()
            )
            rows.append({
                "id": a.id,
                "source": a.source,
                "title": a.title,
                "body": a.content,
                "linker_predicted_hint": [
                    {"ticker": t, "is_primary": m.is_primary, "confidence": m.confidence, "matched_via": m.matched_via}
                    for m, t in mentions
                ],
            })
    finally:
        db.close()

    out_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"exported {len(rows)} article(s) to {out_path}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=_DEFAULT_OUT)
    args = parser.parse_args()
    sys.exit(main(args.out))
```

- [ ] **Step 2: Run the export**

Run: `cd backend && python -m scripts.export_corpus_for_labeling`
Expected: `exported <N> article(s) to .../scratch_corpus_export.json` with N matching Task 2's corpus size.

- [ ] **Step 3: Hand-label 200 articles**

Work through `scratch_corpus_export.json` applying the labeling procedure above. This is manual review/judgment work, not code generation — read each selected article's real `title`/`body`, decide `expected` independently of `linker_predicted_hint`, and accumulate entries. Write the final file directly:

```json
{
  "_note": "ENHANCEMENT_PLAN.md §5.4: 200 REAL articles hand-labeled from a live corpus built by scripts/build_validation_corpus.py on <date>, reviewed against scripts/export_corpus_for_labeling.py's export. Labels were decided by reading each article's actual title+body independently of the entity linker's own predictions (which were shown only as a hint to flag disagreements, never copied into `expected`).",
  "cases": [
    {"id": "real-1042", "title": "...", "body": "...", "expected": [{"ticker": "TCS.NS", "is_primary": true}]}
  ]
}
```

Target exactly 200 entries in `cases`.

- [ ] **Step 4: Write the schema/consistency test**

```python
# backend/tests/test_gold_fixture_schema.py
from __future__ import annotations

import json
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "entity_linking_gold_real.json"

VALID_TICKER_SUFFIX = ".NS"


def test_fixture_has_200_cases():
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(payload["cases"]) == 200


def test_every_case_has_required_fields_and_no_duplicate_ids():
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    seen_ids = set()
    for case in payload["cases"]:
        assert case["id"] not in seen_ids, f"duplicate id {case['id']}"
        seen_ids.add(case["id"])
        assert case["title"].strip()
        assert case["body"].strip()
        for exp in case["expected"]:
            assert exp["ticker"].endswith(VALID_TICKER_SUFFIX)
            assert isinstance(exp["is_primary"], bool)


def test_fixture_has_both_positive_and_negative_cases():
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    negatives = sum(1 for c in payload["cases"] if not c["expected"])
    positives = len(payload["cases"]) - negatives
    assert negatives >= 10, "need real negative cases to measure precision meaningfully"
    assert positives >= 100
```

- [ ] **Step 5: Run the schema test**

Run: `cd backend && python -m pytest tests/test_gold_fixture_schema.py -v`
Expected: PASS (3 passed). If it fails, fix the fixture (missing field, duplicate id, too few negatives) and re-run — do not weaken the test to pass a malformed fixture.

- [ ] **Step 6: Commit**

```bash
git add backend/tests/fixtures/entity_linking_gold_real.json backend/scripts/export_corpus_for_labeling.py backend/tests/test_gold_fixture_schema.py
git commit -m "feat: hand-label 200 real articles for entity-linking validation (ENHANCEMENT_PLAN.md §5.4)"
```

---

### Task 4: Run validation against the real gold set and close any precision gap

**Files:**
- Modify: `backend/nlp/entity_linker.py` (only if Step 1 finds real failures — see Step 3)

**Interfaces:**
- Consumes: `scripts.validate_entity_linking.run(fixture_path: Path, verbose: bool) -> int` (existing, unmodified signature).

- [ ] **Step 1: Run the validator against the real fixture**

Run:
```bash
cd backend && python -m scripts.validate_entity_linking --fixture tests/fixtures/entity_linking_gold_real.json --verbose
```
Record the reported `Primary-mention precision`.

- [ ] **Step 2: If precision ≥ 0.90, stop here — target met, no code change needed.**

- [ ] **Step 3: If precision < 0.90, diagnose from the `--verbose` failure list**

Each failure line names the article id, ticker, and whether it was a false positive (predicted PRIMARY, gold disagrees) or false negative (missed PRIMARY). Group failures by root cause (e.g. a specific ambiguous alias misfiring, a roundup article's primary-selection heuristic disagreeing with how a human reads it, a tier-3 LLM prompt gap). Fix the specific, evidenced cause in `backend/nlp/entity_linker.py` — do not broaden a fix beyond what a failure actually demonstrates.

- [ ] **Step 4: Re-run and iterate**

Run the same command from Step 1 after each fix. Repeat Steps 3–4 until primary-mention precision ≥ 0.90 or until remaining failures are individually reviewed and judged not fixable without a regression elsewhere (document any such case inline as a code comment next to the relevant logic, the same way the existing `_INSTITUTIONAL_PHRASES` comment documents a prior fix-from-validation case).

- [ ] **Step 5: Run the full existing test suite plus both validators to confirm no regression**

```bash
cd backend && python -m pytest -v
python -m scripts.validate_entity_linking --verbose
python -m scripts.validate_entity_linking --fixture tests/fixtures/entity_linking_gold_real.json --verbose
```
Expected: all pytest tests pass; both validators report primary-mention precision ≥ 0.90.

- [ ] **Step 6: Commit (only if Step 3 made changes)**

```bash
git add backend/nlp/entity_linker.py
git commit -m "fix: close entity-linker precision gaps found by real-article validation"
```

---

### Task 5: Promote the real fixture to default and update docs/memory

**Files:**
- Modify: `backend/scripts/validate_entity_linking.py`
- Rename: `backend/tests/fixtures/entity_linking_gold.json` → `backend/tests/fixtures/entity_linking_gold_synthetic.json`
- Rename: `backend/tests/fixtures/entity_linking_gold_real.json` → `backend/tests/fixtures/entity_linking_gold.json`

**Interfaces:**
- Produces: `validate_entity_linking.py`'s `--fixture` default now points at the real 200-article set; the synthetic 50-case ambiguity-trap set remains available as `entity_linking_gold_synthetic.json` for a fast smoke test.

- [ ] **Step 1: Swap the fixtures**

```bash
cd backend/tests/fixtures
mv entity_linking_gold.json entity_linking_gold_synthetic.json
mv entity_linking_gold_real.json entity_linking_gold.json
```

- [ ] **Step 2: Update the module docstring**

In `backend/scripts/validate_entity_linking.py`, replace the docstring's second paragraph (the one starting "The shipped fixture is a 50-example SYNTHETIC starter set...") with:

```python
"""Precision harness for the entity linker (ENHANCEMENT_PLAN.md §5.4).

Runs nlp.entity_linker.link_article over backend/tests/fixtures/entity_linking_gold.json
and reports precision on PRIMARY mentions - the metric §5.4 sets a >=0.90 target
for, since a mislinked article puts the wrong stock in a basket while a missed
one only costs one signal.

The default fixture is 200 REAL articles hand-labeled per §5.4 (see the
fixture's own "_note" field for provenance). entity_linking_gold_synthetic.json
is a smaller synthetic set covering every ambiguity trap named in §5.2 - point
--fixture at it for a fast sanity check that doesn't need the real corpus.

Usage: python -m scripts.validate_entity_linking [--fixture PATH] [--verbose]
"""
```

- [ ] **Step 3: Verify both fixtures still run correctly under their new names**

```bash
cd backend
python -m scripts.validate_entity_linking --verbose
python -m scripts.validate_entity_linking --fixture tests/fixtures/entity_linking_gold_synthetic.json --verbose
```
Expected: both succeed (exit 0), same precision numbers as before the rename.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/fixtures/entity_linking_gold.json backend/tests/fixtures/entity_linking_gold_synthetic.json backend/scripts/validate_entity_linking.py
git commit -m "feat: promote 200-article real gold set to default entity-linking validation fixture"
```

- [ ] **Step 5: Update project memory**

Update `enhancement-plan-progress.md` in the memory directory: mark Phase 2's §5.4 validation gap closed, record the final primary-mention precision number from Task 4, note the `database.py` pgbouncer fix (Task 1) and that it was a real bug independent of Phase 2, and note the Supabase `DATABASE_URL` in `.env` points at an empty/unmigrated database (flag for the user — separate from this plan's scope, since this work deliberately avoided touching it per Global Constraints).

---

## Self-Review Notes

- **Spec coverage:** §5.1 (ticker registry) and §5.2/§5.3 (linker + schema) were already implemented and committed before this plan (`10f2f7a`, `0dba1f8`) — this plan only closes §5.4 (validation) plus the connection bug blocking it. No other §5 subsection has open gaps.
- **Out of scope, deliberately:** wiring the Phase-1-deferred `moneycontrol_top_gainers`/`screener_in_screens`/`trendlyne_analyst_ratings` discovery sources through the now-available entity linker, and loading a full BSE equity list. Neither is part of §5's own deliverables; flag as a possible follow-up, not folded into "complete Phase 2."
- **Type/interface consistency:** `resolve_database_url` (Task 1) is consumed nowhere else in this plan. `build_validation_corpus.py` (Task 2) and `export_corpus_for_labeling.py` (Task 3) both point `DATABASE_URL` at the same `scratch_phase2_corpus.db` path so Task 3 reads the corpus Task 2 built. `entity_linking_gold_real.json`'s schema (Task 3) matches `_load_fixture`'s existing expectation (`payload["cases"]`, each with `id`/`title`/`body`/`expected[].ticker`/`expected[].is_primary`) — verified against the current fixture file.
