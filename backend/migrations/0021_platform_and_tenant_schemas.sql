-- Tenancy foundation, part 1 (ADR-0013, MULTI-TENANCY §3). Creates the `platform` (class P) and
-- `tenant` (class T) schemas, the database roles, and the platform tables. Row-level security for
-- the tenant tables is enabled and forced here; existing class T tables get `tenant_id` in 0022.
--
-- Roles are NOLOGIN groups. Which login role an environment uses is deployment configuration, so
-- no password lives in a migration. A login role must be granted exactly one of these groups.
--   stocksense_app       request-path and worker access; subject to RLS; owns nothing; no BYPASSRLS
--   stocksense_shared    writers of shared (class S) data: scouts, stream engine, auditor
--   stocksense_migrate   owns DDL
--   stocksense_admin_ro  platform support, read-only on class P and aggregates

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stocksense_app') THEN
        CREATE ROLE stocksense_app NOLOGIN NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stocksense_shared') THEN
        CREATE ROLE stocksense_shared NOLOGIN NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stocksense_migrate') THEN
        CREATE ROLE stocksense_migrate NOLOGIN NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stocksense_admin_ro') THEN
        CREATE ROLE stocksense_admin_ro NOLOGIN NOBYPASSRLS;
    END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS platform;
CREATE SCHEMA IF NOT EXISTS tenant;

-- ---------------------------------------------------------------- platform (class P)

CREATE TABLE platform.plans (
    plan_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    quotas JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE platform.tenants (
    tenant_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    plan_id TEXT NOT NULL REFERENCES platform.plans (plan_id),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'pending_deletion', 'deleted')),
    status_reason TEXT,
    trading_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    deletion_requested_at TIMESTAMPTZ,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE platform.users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL,
    display_name TEXT,
    password_hash TEXT,
    platform_role TEXT CHECK (platform_role IN ('platform_admin', 'platform_support')),
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ux_platform_users_email ON platform.users (lower(email));

-- Append-only and hash-chained per tenant. The application computes `prev_hash` and `hash`
-- in the same transaction as the audited action; the trigger below forbids rewriting history.
CREATE TABLE platform.audit_log (
    audit_id BIGSERIAL PRIMARY KEY,
    tenant_id UUID,
    actor_id UUID,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('user', 'platform', 'system', 'support')),
    action TEXT NOT NULL,
    target TEXT,
    before JSONB,
    after JSONB,
    request_id TEXT,
    ip TEXT,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    prev_hash TEXT,
    hash TEXT NOT NULL
);
CREATE INDEX ix_audit_log_tenant_time ON platform.audit_log (tenant_id, known_time DESC);

CREATE FUNCTION platform.forbid_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'platform.audit_log is append-only';
END
$$;
CREATE TRIGGER audit_log_append_only
    BEFORE UPDATE OR DELETE ON platform.audit_log
    FOR EACH ROW EXECUTE FUNCTION platform.forbid_audit_change();
CREATE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON platform.audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION platform.forbid_audit_change();

CREATE TABLE platform.usage_llm (
    tenant_id UUID NOT NULL REFERENCES platform.tenants (tenant_id),
    day DATE NOT NULL,
    task TEXT NOT NULL,
    model TEXT NOT NULL,
    calls INT NOT NULL DEFAULT 0,
    tokens_in BIGINT NOT NULL DEFAULT 0,
    tokens_out BIGINT NOT NULL DEFAULT 0,
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, day, task, model)
);

CREATE TABLE platform.usage_metered (
    tenant_id UUID NOT NULL REFERENCES platform.tenants (tenant_id),
    day DATE NOT NULL,
    dimension TEXT NOT NULL,
    amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, day, dimension)
);

CREATE TABLE platform.support_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES platform.tenants (tenant_id),
    requested_by UUID NOT NULL REFERENCES platform.users (user_id),
    approved_by UUID REFERENCES platform.users (user_id),
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    approved_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ
);

CREATE TABLE platform.incidents (
    incident_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    severity TEXT NOT NULL CHECK (severity IN ('S1', 'S2', 'S3', 'S4')),
    title TEXT NOT NULL,
    summary TEXT,
    opened_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at TIMESTAMPTZ
);

-- ---------------------------------------------------------------- tenant (class T)
-- Every table carries tenant_id, forced RLS, and a policy with USING and WITH CHECK. The setting is
-- read WITHOUT missing_ok, so a request that forgot to set the tenant raises instead of seeing rows.

CREATE TABLE tenant.members (
    tenant_id UUID NOT NULL DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    user_id UUID NOT NULL REFERENCES platform.users (user_id),
    role TEXT NOT NULL CHECK (role IN ('owner', 'trader', 'member', 'viewer')),
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE tenant.sessions (
    tenant_id UUID NOT NULL DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    session_id UUID NOT NULL DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES platform.users (user_id),
    refresh_token_hash TEXT NOT NULL,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    PRIMARY KEY (tenant_id, session_id)
);

CREATE TABLE tenant.broker_connections (
    tenant_id UUID NOT NULL DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    connection_id UUID NOT NULL DEFAULT gen_random_uuid(),
    provider TEXT NOT NULL,
    ciphertext BYTEA NOT NULL,
    key_version INT NOT NULL,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    disconnected_at TIMESTAMPTZ,
    PRIMARY KEY (tenant_id, connection_id)
);

CREATE TABLE tenant.data_keys (
    tenant_id UUID NOT NULL DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    key_version INT NOT NULL,
    wrapped_key BYTEA,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    destroyed_at TIMESTAMPTZ,
    PRIMARY KEY (tenant_id, key_version)
);

CREATE TABLE tenant.quota_overrides (
    tenant_id UUID NOT NULL DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    dimension TEXT NOT NULL,
    limit_value BIGINT NOT NULL,
    reason TEXT NOT NULL,
    set_by UUID,
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ,
    PRIMARY KEY (tenant_id, dimension)
);

DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['members', 'sessions', 'broker_connections', 'data_keys', 'quota_overrides']
    LOOP
        EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON tenant.%I '
            'USING (tenant_id = current_setting(''app.tenant_id'')::uuid) '
            'WITH CHECK (tenant_id = current_setting(''app.tenant_id'')::uuid)', t);
    END LOOP;
END
$$;

-- The audit log is readable by its own tenant only (platform rows with a NULL tenant are written
-- and read by the migrate/admin roles, which are not subject to this policy path).
ALTER TABLE platform.audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform.audit_log FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON platform.audit_log
    USING (tenant_id = current_setting('app.tenant_id')::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);

-- ---------------------------------------------------------------- seed and class comments

INSERT INTO platform.plans (plan_id, name, quotas) VALUES
    ('owner', 'Owner (single-user deployment)', '{}'::jsonb),
    ('free', 'Free', '{"api_requests_per_minute": 120, "chat_turns_per_day": 20,
                      "deep_analyses_per_day": 3, "symbols_watched": 50, "alert_rules": 20}'::jsonb);

COMMENT ON TABLE platform.plans IS 'class: P';
COMMENT ON TABLE platform.tenants IS 'class: P';
COMMENT ON TABLE platform.users IS 'class: P';
-- class P, not T: tenant_id is NULL for platform events. RLS still limits tenants to their own rows.
COMMENT ON TABLE platform.audit_log IS 'class: P';
COMMENT ON TABLE platform.usage_llm IS 'class: P';
COMMENT ON TABLE platform.usage_metered IS 'class: P';
COMMENT ON TABLE platform.support_sessions IS 'class: P';
COMMENT ON TABLE platform.incidents IS 'class: P';
COMMENT ON TABLE tenant.members IS 'class: T';
COMMENT ON TABLE tenant.sessions IS 'class: T';
COMMENT ON TABLE tenant.broker_connections IS 'class: T';
COMMENT ON TABLE tenant.data_keys IS 'class: T';
COMMENT ON TABLE tenant.quota_overrides IS 'class: T';
