-- The record of the daily pipeline (MULTI-AGENT-PLATFORM-PLAN phase 1): one row per step per
-- attempt, appended only. The app reads it to show the last completed run.
CREATE TABLE ledger.pipeline_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_date DATE NOT NULL,
    step TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'skipped', 'failed')),
    counts JSONB NOT NULL DEFAULT '{}'::jsonb,
    detail TEXT,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_pipeline_runs_step_finished ON ledger.pipeline_runs (step, finished_at DESC);
CREATE INDEX ix_pipeline_runs_date ON ledger.pipeline_runs (run_date);

COMMENT ON TABLE ledger.pipeline_runs IS 'class: S';

SELECT platform.apply_class_grants();
