-- ledger.config_versions: versioned runtime-tunable config (TRD §4, packages/config
-- runtime_config.py). Insert-only, like all ledger facts; `RuntimeConfig.get()` reads the row
-- with the greatest `known_time <= as_of`.
CREATE TABLE ledger.config_versions (
    key TEXT NOT NULL,
    value JSONB NOT NULL,
    actor TEXT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (key, known_time)
);

CREATE INDEX ix_ledger_config_versions_key_known_time
    ON ledger.config_versions (key, known_time DESC);

-- ledger.snapshots: immutable references to the data state a run pinned at start
-- (ARCHITECTURE §3.5). `snapshot_id` is the content hash produced by
-- `stocksense_domain.SnapshotId.from_parts(...)`.
CREATE TABLE ledger.snapshots (
    snapshot_id TEXT PRIMARY KEY,
    market_watermark TEXT NOT NULL,
    evidence_ledger_offset TEXT NOT NULL,
    model_versions JSONB NOT NULL,
    config_version TEXT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL
);
