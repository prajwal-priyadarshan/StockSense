-- Belief engine state (REMAINING-WORK E-06, E-09, E-10).
--
-- 1. `ledger.belief_versions` gains `live` and `version`. The end-of-day job writes one official
--    belief per (symbol, horizon, day), and reliability and tempering are fitted from those only.
--    The long-running engine writes intraday versions marked `live`, which must never feed that
--    fit (it would count one forecast many times), so the fit and the official reads exclude them
--    while "latest belief" reads include them (newest wins).
-- 2. `ledger.challenges`: Skeptic challenges as rows (they were a JSON column on a belief).
-- 3. `projection.*`: rebuildable read models derived from the ledger. Dropping and rebuilding
--    them loses nothing.

ALTER TABLE ledger.belief_versions
    ADD COLUMN live BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN version TEXT;

CREATE INDEX ix_belief_live ON ledger.belief_versions (symbol, horizon, known_time DESC);

CREATE TABLE ledger.challenges (
    challenge_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    as_of DATE NOT NULL,
    check_name TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('downweight', 'widen', 'block')),
    target_keys JSONB NOT NULL,
    factor DOUBLE PRECISION,
    rationale TEXT NOT NULL DEFAULT '',
    raised_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_challenges_symbol_asof ON ledger.challenges (symbol, as_of DESC);

CREATE TABLE projection.belief_state_current (
    symbol TEXT NOT NULL,
    horizon INT NOT NULL,
    as_of DATE NOT NULL,
    probabilities JSONB NOT NULL,
    total_weight DOUBLE PRECISION NOT NULL,
    top_keys JSONB NOT NULL,
    no_edge BOOLEAN NOT NULL,
    no_edge_reasons JSONB NOT NULL,
    lr_table_version TEXT NOT NULL,
    tau DOUBLE PRECISION NOT NULL,
    version TEXT NOT NULL,
    computed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, horizon)
);

CREATE TABLE projection.evidence_active (
    evidence_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    evidence_key TEXT NOT NULL,
    source TEXT NOT NULL,
    cluster_id TEXT NOT NULL,
    valid_date DATE NOT NULL,
    known_time TIMESTAMPTZ NOT NULL,
    half_life_sessions DOUBLE PRECISION NOT NULL
);

CREATE INDEX ix_evidence_active_symbol ON projection.evidence_active (symbol, valid_date DESC);

COMMENT ON TABLE ledger.challenges IS 'class: S';
COMMENT ON TABLE projection.belief_state_current IS 'class: S';
COMMENT ON TABLE projection.evidence_active IS 'class: S';

-- `apply_class_grants()` does not cover the projection schema, so grant it here, same as class S.
GRANT USAGE ON SCHEMA projection TO stocksense_app, stocksense_shared, stocksense_admin_ro;
GRANT SELECT ON projection.belief_state_current, projection.evidence_active
    TO stocksense_app, stocksense_admin_ro;
GRANT SELECT, INSERT, UPDATE, DELETE ON projection.belief_state_current,
    projection.evidence_active TO stocksense_shared;

SELECT platform.apply_class_grants();
