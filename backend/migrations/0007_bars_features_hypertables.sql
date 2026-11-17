-- market.bars_1s: short-retention hypertable for 1-second bars (TRD §8.1). Smaller chunk
-- interval than bars_1m/1d since it's high-volume and short-lived by design.
CREATE TABLE market.bars_1s (
    symbol TEXT NOT NULL,
    bar_start TIMESTAMPTZ NOT NULL,
    bar_end TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume BIGINT NOT NULL,
    vwap DOUBLE PRECISION,
    trades INT,
    is_final BOOLEAN NOT NULL DEFAULT true,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

SELECT create_hypertable('market.bars_1s', 'bar_start', chunk_time_interval => INTERVAL '1 hour');
CREATE INDEX ix_market_bars_1s_symbol_bar_start ON market.bars_1s (symbol, bar_start DESC);
-- Retention/compression policy intentionally not added yet (ADR needed first, per Phase 00 risk
-- table "don't over-engineer tooling") - add once a phase actually needs it enforced.

-- market.features_1m / features_1d: streaming feature snapshots per bar (PHASE-02 §6.5.3).
CREATE TABLE market.features_1m (
    symbol TEXT NOT NULL,
    bar_start TIMESTAMPTZ NOT NULL,
    log_return DOUBLE PRECISION,
    realized_vol_5m DOUBLE PRECISION,
    realized_vol_30m DOUBLE PRECISION,
    vwap_deviation DOUBLE PRECISION,
    volume_z_score DOUBLE PRECISION,
    range_expansion DOUBLE PRECISION,
    gap_vs_prev_close DOUBLE PRECISION,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

SELECT create_hypertable('market.features_1m', 'bar_start');
CREATE INDEX ix_market_features_1m_symbol_bar_start ON market.features_1m (symbol, bar_start DESC);

CREATE TABLE market.features_1d (
    symbol TEXT NOT NULL,
    bar_start TIMESTAMPTZ NOT NULL,
    log_return DOUBLE PRECISION,
    realized_vol_20d DOUBLE PRECISION,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

SELECT create_hypertable('market.features_1d', 'bar_start');
CREATE INDEX ix_market_features_1d_symbol_bar_start ON market.features_1d (symbol, bar_start DESC);
