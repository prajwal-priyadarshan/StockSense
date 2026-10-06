-- Sentinel alerts (PHASE-06 §6.3). Rules are configuration; state is what each rule last saw for
-- each subject, so a crossing fires once. Alert ids are deterministic, so a rerun writes nothing new.
CREATE TABLE app.alert_rules (
    rule_id TEXT PRIMARY KEY,
    expression TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    cooldown_seconds INT NOT NULL CHECK (cooldown_seconds >= 0),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ledger.sentinel_state (
    rule_id TEXT NOT NULL REFERENCES app.alert_rules (rule_id),
    subject TEXT NOT NULL,
    active BOOLEAN NOT NULL,
    last_fired TIMESTAMPTZ,
    PRIMARY KEY (rule_id, subject)
);

CREATE TABLE ledger.alerts (
    alert_id TEXT PRIMARY KEY,
    rule_id TEXT NOT NULL REFERENCES app.alert_rules (rule_id),
    subject TEXT NOT NULL,
    severity TEXT NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    fired_at TIMESTAMPTZ NOT NULL,
    causes JSONB NOT NULL DEFAULT '[]'::jsonb,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX ix_alerts_fired ON ledger.alerts (fired_at DESC);
