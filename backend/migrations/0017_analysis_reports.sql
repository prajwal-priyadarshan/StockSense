-- Deep-analysis reports (PHASE-06 §6.1). One row per workflow run; a re-run of the same
-- (symbol, horizon, snapshot date) returns this row instead of doing the work again.
CREATE TABLE ledger.analysis_reports (
    workflow_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    horizon INT NOT NULL,
    snapshot_date DATE NOT NULL,
    stages JSONB NOT NULL DEFAULT '[]'::jsonb,
    narrative TEXT,
    answer_source TEXT NOT NULL,
    reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    facts JSONB NOT NULL DEFAULT '[]'::jsonb,
    completed_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_analysis_symbol_snapshot ON ledger.analysis_reports (symbol, snapshot_date DESC);
