-- StockSense is single-user in v1 (TRD §7.1). The gateway and tick ingestor address that user by
-- this fixed sentinel id, so the row must exist for app.watchlists' foreign key to be satisfiable.
INSERT INTO app.users (user_id, email, display_name)
VALUES ('00000000-0000-0000-0000-000000000001', 'owner@stocksense.local', 'Owner')
ON CONFLICT (user_id) DO NOTHING;
