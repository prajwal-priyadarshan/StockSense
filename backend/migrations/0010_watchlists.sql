-- app.watchlists: per-user watchlist, bitemporal (TRD §8.1, PHASE-02 §6.8 `/v1/watchlist`).
-- StockSense is single-user in v1, but this still models per-user ownership via app.users.
CREATE TABLE app.watchlists (
    user_id UUID NOT NULL REFERENCES app.users (user_id),
    symbols JSONB NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, known_time)
);

CREATE INDEX ix_app_watchlists_user_known_time ON app.watchlists (user_id, known_time DESC);
