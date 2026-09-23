-- app.users / app.settings (TRD §8.1). StockSense is single-user in v1, but the table still
-- models a user so later phases (watchlists, alert rules, conversations) have a stable FK target.
CREATE TABLE app.users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    display_name TEXT,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Per-user settings are also bitemporal facts: insert-only, latest `known_time` wins.
CREATE TABLE app.settings (
    user_id UUID NOT NULL REFERENCES app.users (user_id),
    key TEXT NOT NULL,
    value JSONB NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, key, known_time)
);
