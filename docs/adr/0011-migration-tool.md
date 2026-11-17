# ADR 0011: Database migration tool

Status: accepted
Date: 2026-09-23

Context: Phase 01 needs a way to apply versioned SQL migrations (schemas, extensions, tables) to
Postgres/TimescaleDB, both locally and in CI, per PHASE-01 §6.8. `TRD.md` §2 does not pin a
migration tool. The options named in the phase plan are Alembic or plain SQL with a runner.

Decision: **Plain numbered SQL files** (`backend/migrations/NNNN_description.sql`) applied in order
by a small runner script (`backend/scripts/run_migrations`), which tracks applied filenames in a
`ledger.schema_migrations` table and applies whatever hasn't run yet, each inside its own
transaction. No ORM, no Python migration DSL.

Alternatives considered:
- **Alembic** — the natural choice if the project used SQLAlchemy models, but StockSense's data
  access layer (`packages/data_access`) is raw `asyncpg` + hand-written SQL (no ORM), so Alembic
  would add a dependency and a DSL purely for migration bookkeeping that a ~40-line runner already
  covers. TimescaleDB-specific DDL (`create_hypertable`, partition management) is also easier to
  express as plain SQL than through Alembic's op abstractions, which are Postgres-hypertable-naive.

Consequences: Every schema change is a new numbered `.sql` file, applied by
`backend/scripts/run_migrations`; `make setup`/CI call it after infra is up. Rollback is
forward-only (write a new migration that reverses the change) — acceptable for a
single-environment personal project at this stage; revisit if multi-environment migration
rollback becomes a real need.

Verification notes: None external — an internal tooling choice, not a fact to verify.
