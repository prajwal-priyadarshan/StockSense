-- ledger.forecasts: every issued forecast and, once matured, its resolution (TRD §8, PHASE-03 §6.7-6.8).
-- Rows are keyed by a deterministic id, so re-running an issue step for the same day is a no-op.
-- `origin` separates live forecasts from walk-forward backfill, which is scored but never used for
-- live drift.
CREATE TABLE ledger.forecasts (
    forecast_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    model TEXT NOT NULL,
    horizon INT NOT NULL CHECK (horizon >= 1),
    origin TEXT NOT NULL DEFAULT 'live' CHECK (origin IN ('live', 'backfill')),
    issue_date DATE NOT NULL,
    maturity_date DATE NOT NULL,
    issue_close DOUBLE PRECISION NOT NULL,
    quantiles JSONB NOT NULL,
    baseline_quantiles JSONB NOT NULL,
    scenario_probs JSONB NOT NULL,
    sigma_h DOUBLE PRECISION NOT NULL,
    -- When the forecast could first be known: the live issue time, or for a walk-forward
    -- backfill, the close of its issue session. Never the time the backfill ran.
    issued_known_time TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
    realised_return DOUBLE PRECISION,
    realised_scenario TEXT,
    metrics JSONB,
    resolved_known_time TIMESTAMPTZ,
    CHECK ((status = 'resolved') = (realised_return IS NOT NULL))
);

CREATE INDEX ix_forecasts_status_maturity ON ledger.forecasts (status, maturity_date);
CREATE INDEX ix_forecasts_symbol_issue ON ledger.forecasts (symbol, issue_date DESC);
CREATE INDEX ix_forecasts_origin_status ON ledger.forecasts (origin, status);
