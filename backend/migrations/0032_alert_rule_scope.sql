-- An alert rule watches the whole universe, only the owner's watchlist, or only their holdings
-- (REMAINING-WORK G-15). Existing rules keep watching everything.
ALTER TABLE app.alert_rules
    ADD COLUMN scope TEXT NOT NULL DEFAULT 'universe'
    CHECK (scope IN ('universe', 'watchlist', 'holdings'));
