-- Belief engine ledger (PHASE-04 §6.1-6.5). Rows are append-only; a belief row is keyed by its
-- deterministic id so re-running a day is a no-op.

-- Evidence events: one row per (symbol, session, evidence key). `valid_date` is the session the
-- event happened on; `known_time` is when the engine could first have used it.
CREATE TABLE ledger.evidence (
    evidence_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    evidence_key TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    strength TEXT NOT NULL CHECK (strength IN ('weak', 'strong')),
    source TEXT NOT NULL,
    cluster_id TEXT NOT NULL,
    valid_date DATE NOT NULL,
    known_time TIMESTAMPTZ NOT NULL,
    half_life_sessions DOUBLE PRECISION NOT NULL CHECK (half_life_sessions > 0)
);

CREATE INDEX ix_evidence_symbol_valid ON ledger.evidence (symbol, valid_date DESC);

-- Likelihood-ratio tables, versioned by the fit cutoff. evidence_key '*' holds the base rates
-- (lr is the base probability there, n_obs the sample size), so one table is self-contained.
CREATE TABLE ledger.lr_tables (
    table_version TEXT NOT NULL,
    evidence_key TEXT NOT NULL,
    horizon INT NOT NULL,
    scenario TEXT NOT NULL,
    lr DOUBLE PRECISION NOT NULL,
    n_obs INT NOT NULL,
    fitted_through DATE NOT NULL,
    PRIMARY KEY (table_version, evidence_key, horizon, scenario)
);

-- One belief per (symbol, horizon, issue date). `raw` and `raw_by_source` are untempered, so tau
-- and reliability can be refitted from history without rerunning the evidence.
CREATE TABLE ledger.belief_versions (
    belief_id TEXT PRIMARY KEY,
    forecast_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    horizon INT NOT NULL,
    issue_date DATE NOT NULL,
    tau DOUBLE PRECISION NOT NULL,
    lr_table_version TEXT NOT NULL,
    prior JSONB NOT NULL,
    raw JSONB NOT NULL,
    raw_by_source JSONB NOT NULL,
    probabilities JSONB NOT NULL,
    total_weight DOUBLE PRECISION NOT NULL,
    top_keys JSONB NOT NULL,
    no_edge BOOLEAN NOT NULL,
    no_edge_reasons JSONB NOT NULL,
    known_time TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_belief_symbol_issue ON ledger.belief_versions (symbol, issue_date DESC);
CREATE INDEX ix_belief_forecast ON ledger.belief_versions (forecast_id);

-- Source reliability weights and the tempering tau, as of a date (fitted from resolved beliefs).
CREATE TABLE ledger.reliability (
    as_of DATE NOT NULL,
    source TEXT NOT NULL,
    horizon INT NOT NULL,
    weight DOUBLE PRECISION NOT NULL,
    n_resolved INT NOT NULL,
    PRIMARY KEY (as_of, source, horizon)
);

CREATE TABLE ledger.tempering (
    as_of DATE NOT NULL,
    horizon INT NOT NULL,
    tau DOUBLE PRECISION NOT NULL,
    n_resolved INT NOT NULL,
    PRIMARY KEY (as_of, horizon)
);
