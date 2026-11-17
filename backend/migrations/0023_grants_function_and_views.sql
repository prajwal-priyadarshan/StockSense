-- Grants by class as a reusable function (REMAINING-WORK A-18). Every migration that adds a table
-- must classify it with `COMMENT ON TABLE ... IS 'class: S|T|P'` and then call
-- `SELECT platform.apply_class_grants();`. tests/integration/test_runtime_roles.py fails if a
-- table or view is left without the privileges its class implies.
--
--   class T  stocksense_app: SELECT, INSERT, UPDATE, DELETE (RLS scopes it to the tenant)
--   class S  stocksense_app, stocksense_admin_ro: SELECT; stocksense_shared: full access
--   class P  no grant here; platform tables get explicit grants in the migration that creates them
--   views    (continuous aggregates over class S bars) SELECT for app, admin_ro and shared

CREATE OR REPLACE FUNCTION platform.apply_class_grants() RETURNS void
LANGUAGE plpgsql AS $$
DECLARE r RECORD;
BEGIN
    FOR r IN
        SELECT n.nspname AS s, c.relname AS t, c.relkind AS k,
               obj_description(c.oid, 'pg_class') AS cls
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p', 'v') AND NOT c.relispartition
          AND n.nspname IN ('app', 'ledger', 'market', 'docs', 'trading', 'tenant', 'platform')
    LOOP
        IF r.k = 'v' THEN
            EXECUTE format(
                'GRANT SELECT ON %I.%I TO stocksense_app, stocksense_shared, stocksense_admin_ro',
                r.s, r.t);
        ELSIF r.cls = 'class: T' THEN
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO stocksense_app', r.s, r.t);
        ELSIF r.cls = 'class: S' THEN
            EXECUTE format('GRANT SELECT ON %I.%I TO stocksense_app, stocksense_admin_ro', r.s, r.t);
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO stocksense_shared', r.s, r.t);
        END IF;
    END LOOP;
END
$$;

SELECT platform.apply_class_grants();
