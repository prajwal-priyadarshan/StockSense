-- Skeptic challenges applied to each belief (PHASE-05 §6.8). Empty when no check fired.
ALTER TABLE ledger.belief_versions ADD COLUMN challenges JSONB NOT NULL DEFAULT '[]'::jsonb;
