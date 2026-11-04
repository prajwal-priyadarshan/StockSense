-- Empty hypertables for 1-minute and 1-day bars (TRD §8.1). Populated starting Phase 02 (the
-- stream engine); this migration only creates the shape.
CREATE TABLE market.bars_1m (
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

-- Classic 2-arg form for broad TimescaleDB version compatibility (ADR-0002: exact version pinned
-- via `uv.lock`/the Docker image tag, not hardcoded here).
SELECT create_hypertable('market.bars_1m', 'bar_start');
CREATE INDEX ix_market_bars_1m_symbol_bar_start ON market.bars_1m (symbol, bar_start DESC);

CREATE TABLE market.bars_1d (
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

SELECT create_hypertable('market.bars_1d', 'bar_start');
CREATE INDEX ix_market_bars_1d_symbol_bar_start ON market.bars_1d (symbol, bar_start DESC);
