-- market.instruments: broker instrument master, bitemporal (PHASE-02 §6.2).
CREATE TABLE market.instruments (
    instrument_token BIGINT NOT NULL,
    trading_symbol TEXT NOT NULL,
    exchange TEXT NOT NULL,
    segment TEXT NOT NULL,
    lot_size INT NOT NULL,
    tick_size DOUBLE PRECISION NOT NULL,
    isin TEXT,
    known_time TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (instrument_token, known_time)
);

CREATE INDEX ix_market_instruments_symbol_known_time
    ON market.instruments (trading_symbol, known_time DESC);

-- app.universes: versioned symbol lists (watchlist/nifty50/nifty500 - ADR-0009) - PHASE-02
-- §6.2.3. Insert-only: a new universe version is a new row, never an edit to an old one.
CREATE TABLE app.universes (
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    symbols JSONB NOT NULL,
    version INT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (name, version)
);
