-- Phase 5 of MULTI-AGENT-PLATFORM-PLAN. Trust is fitted from each source's contribution at full
-- weight, so a low weight cannot keep itself low; and each day records which evidence had not
-- worked in that day's market regime, so the live engine applies the same cut as the daily run.

ALTER TABLE ledger.belief_versions ADD COLUMN unit_raw_by_source JSONB;

CREATE TABLE ledger.regime_checks (
    as_of DATE PRIMARY KEY,
    regime TEXT NOT NULL,
    mismatched JSONB NOT NULL  -- {"<horizon>": ["<evidence key>", ...]}
);

COMMENT ON TABLE ledger.regime_checks IS 'class: S';

SELECT platform.apply_class_grants();
