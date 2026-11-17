-- The tenant service's database role (REMAINING-WORK A-33 to A-41, ADR-0013).
--
-- The tenant service creates tenants and users, runs login, and exports or deletes a tenant's data.
-- Those are platform operations, so it gets its own role rather than widening `stocksense_app`:
--   stocksense_tenant  platform tables: read, plus write to tenants, users, support sessions, audit
--                      log; tenant.* via RLS; read and delete on class T tables for export/deletion.
-- It is NOBYPASSRLS like every other role. For a tenant's data it still sets that tenant's context.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stocksense_tenant') THEN
        CREATE ROLE stocksense_tenant NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;

-- "Which workspaces am I a member of?" must work before any tenant is chosen. A second, read-only
-- policy lets a caller see their own membership rows when `app.user_id` is set (set_config, per
-- transaction, like app.tenant_id). Permissive policies are OR-ed, so this only ever adds rows
-- that belong to that user.
CREATE POLICY user_membership ON tenant.members FOR SELECT
    USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);

-- platform.audit_log is class P (platform events have a NULL tenant), so its tenant policy must not
-- raise when no tenant is set: PostgreSQL evaluates every policy, and a raise would block platform
-- events. Unset still fails closed: it matches no rows and WITH CHECK rejects writes.
DROP POLICY tenant_isolation ON platform.audit_log;
CREATE POLICY tenant_isolation ON platform.audit_log
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- Platform events (tenant_id NULL, for example "platform admin suspended a tenant") are written and
-- read by the tenant service only.
CREATE POLICY platform_events_insert ON platform.audit_log FOR INSERT TO stocksense_tenant
    WITH CHECK (tenant_id IS NULL);
CREATE POLICY platform_events_read ON platform.audit_log FOR SELECT TO stocksense_tenant
    USING (tenant_id IS NULL);

-- Grants by class, now including the tenant service (export reads, deletion deletes).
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
            EXECUTE format('GRANT SELECT, DELETE ON %I.%I TO stocksense_tenant', r.s, r.t);
        ELSIF r.cls = 'class: S' THEN
            EXECUTE format('GRANT SELECT ON %I.%I TO stocksense_app, stocksense_admin_ro', r.s, r.t);
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO stocksense_shared', r.s, r.t);
        END IF;
    END LOOP;
END
$$;

SELECT platform.apply_class_grants();

GRANT USAGE ON SCHEMA platform, tenant, app, ledger, trading TO stocksense_tenant;
GRANT SELECT ON platform.plans TO stocksense_tenant;
GRANT SELECT, INSERT, UPDATE ON platform.tenants, platform.users TO stocksense_tenant;
GRANT SELECT, INSERT ON platform.audit_log TO stocksense_tenant;
GRANT SELECT, INSERT, UPDATE ON platform.support_sessions TO stocksense_tenant;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    tenant.members, tenant.sessions, tenant.broker_connections, tenant.data_keys,
    tenant.quota_overrides TO stocksense_tenant;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA platform TO stocksense_tenant;
