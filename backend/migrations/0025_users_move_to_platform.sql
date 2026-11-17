-- Real users live in platform.users (REMAINING-WORK A-15). The three tenant tables that pointed at
-- the legacy single-user table app.users now point at platform.users. Migration 0022 already copied
-- every existing app.users row into platform.users with the same id, so no row is orphaned.
-- app.users is kept (empty of new data) until nothing reads it; drop it in a later migration.

ALTER TABLE app.settings DROP CONSTRAINT settings_user_id_fkey;
ALTER TABLE app.settings
    ADD CONSTRAINT settings_user_id_fkey FOREIGN KEY (user_id) REFERENCES platform.users (user_id);

ALTER TABLE app.watchlists DROP CONSTRAINT watchlists_user_id_fkey;
ALTER TABLE app.watchlists
    ADD CONSTRAINT watchlists_user_id_fkey FOREIGN KEY (user_id) REFERENCES platform.users (user_id);

ALTER TABLE ledger.conversations DROP CONSTRAINT conversations_user_id_fkey;
ALTER TABLE ledger.conversations
    ADD CONSTRAINT conversations_user_id_fkey
    FOREIGN KEY (user_id) REFERENCES platform.users (user_id);

-- The tenant service creates a new workspace's default settings and watchlist in the same
-- transaction as the workspace itself.
GRANT INSERT ON app.settings, app.watchlists TO stocksense_tenant;
