-- The tick ingestor must subscribe to the union of every active workspace's watched symbols, but
-- app.watchlists is class T and row-level security hides other tenants' rows from it, rightly.
-- This function is the one deliberate opening: it returns only (tenant_id, symbol) pairs, only for
-- active workspaces, and nothing else (no user ids, no timestamps). It runs with its owner's
-- rights; EXECUTE is granted to the shared-data role the workers use and revoked from everyone
-- else. (REMAINING-WORK C-12.)
CREATE OR REPLACE FUNCTION platform.active_watchlist_symbols(as_of TIMESTAMPTZ)
RETURNS TABLE (tenant_id UUID, symbol TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, app, platform AS $$
    SELECT DISTINCT latest.tenant_id, jsonb_array_elements_text(latest.symbols)
    FROM (
        SELECT DISTINCT ON (w.tenant_id, w.user_id) w.tenant_id, w.symbols
        FROM app.watchlists w
        JOIN platform.tenants t ON t.tenant_id = w.tenant_id AND t.status = 'active'
        WHERE w.known_time <= as_of
        ORDER BY w.tenant_id, w.user_id, w.known_time DESC
    ) latest
$$;

REVOKE ALL ON FUNCTION platform.active_watchlist_symbols(TIMESTAMPTZ) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform.active_watchlist_symbols(TIMESTAMPTZ) TO stocksense_shared;
