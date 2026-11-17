# ADR 0021: Skip Dagster; use Temporal and scripts for pipelines

Status: proposed (recommendation); supersedes the Dagster requirement in PHASE-03 §6.9, FOLDER-STRUCTURE §5, ARCHITECTURE §4.10 if accepted
Date: 2026-11-16

Context: The docs call for Dagster for training, backfill and evaluation pipelines. `backend/pipelines/` is
empty. The EOD cycle runs as a Temporal workflow plus operator scripts, and Dagster was deliberately not
started (2026-10-13 note). Dagster adds a service to run and operate.

Decision: Do not adopt Dagster now. Batch jobs (`backfill_features`, `fit_priors`, `build_lr_tables`,
`train_quantile_models`, `walk_forward_report`, `evaluate_candidate`, `usage_rollup`, `retention_sweep`) are
idempotent scripts under `backend/scripts/`, scheduled by Temporal where durability matters.

Alternatives considered: Dagster (asset lineage and a UI, at the cost of another service); cron only (no
retries or history).

Consequences: No asset lineage UI. Reconsider if the number of pipelines or their dependencies grows beyond
what scripts and Temporal schedules handle clearly.
