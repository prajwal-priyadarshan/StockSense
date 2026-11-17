-- Tenancy foundation, part 2 (ADR-0013). For every class T table: add tenant_id, make the keys
-- per-tenant, enable and FORCE row-level security with a USING + WITH CHECK policy, and lead
-- indexes with tenant_id. Then classify every table with a comment and grant by class.
--
-- Existing single-user rows are attributed to a seeded owner tenant so nothing is lost.
-- tenant_id defaults to the session's app.tenant_id, so an insert takes its tenant from the
-- context; WITH CHECK rejects a payload that names a different tenant, and an unset context
-- raises (current_setting is read without missing_ok).
--
-- Superusers bypass RLS. The application must connect as a login role that is a member of
-- stocksense_app and owns no tenant table (tests/integration/test_tenancy_schema.py asserts it).

-- ---------------------------------------------------------------- owner tenant for existing data
INSERT INTO platform.tenants (tenant_id, name, plan_id)
VALUES ('00000000-0000-0000-0000-00000000de7a', 'Owner workspace', 'owner')
ON CONFLICT (tenant_id) DO NOTHING;

INSERT INTO platform.users (user_id, email, display_name)
SELECT user_id, email, display_name FROM app.users
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO tenant.members (tenant_id, user_id, role)
SELECT '00000000-0000-0000-0000-00000000de7a', user_id, 'owner' FROM platform.users
ON CONFLICT (tenant_id, user_id) DO NOTHING;

-- ---------------------------------------------------------------- tenant_id on class T tables
DO $$
DECLARE
    t TEXT;
    owner_tenant CONSTANT UUID := '00000000-0000-0000-0000-00000000de7a';
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'app.settings', 'app.watchlists', 'app.alert_rules', 'ledger.sentinel_state',
        'ledger.alerts', 'ledger.conversations', 'ledger.messages', 'ledger.analysis_reports',
        'trading.proposals', 'trading.orders', 'trading.order_transitions', 'trading.fills',
        'trading.positions', 'trading.killswitch', 'trading.killswitch_audit',
        'trading.reconciliations']
    LOOP
        EXECUTE format('ALTER TABLE %s ADD COLUMN tenant_id UUID', t);
        EXECUTE format('UPDATE %s SET tenant_id = %L', t, owner_tenant);
        EXECUTE format('ALTER TABLE %s ALTER COLUMN tenant_id SET NOT NULL', t);
        EXECUTE format(
            'ALTER TABLE %s ALTER COLUMN tenant_id SET DEFAULT current_setting(''app.tenant_id'')::uuid', t);
        EXECUTE format(
            'ALTER TABLE %s ADD FOREIGN KEY (tenant_id) REFERENCES platform.tenants (tenant_id)', t);
    END LOOP;
END
$$;

-- ---------------------------------------------------------------- per-tenant keys
-- app
ALTER TABLE app.settings DROP CONSTRAINT settings_pkey;
ALTER TABLE app.settings ADD PRIMARY KEY (tenant_id, user_id, key, known_time);

ALTER TABLE app.watchlists DROP CONSTRAINT watchlists_pkey;
ALTER TABLE app.watchlists ADD PRIMARY KEY (tenant_id, user_id, known_time);
DROP INDEX app.ix_app_watchlists_user_known_time;
CREATE INDEX ix_app_watchlists_tenant_user_known_time
    ON app.watchlists (tenant_id, user_id, known_time DESC);

ALTER TABLE app.alert_rules DROP CONSTRAINT alert_rules_pkey CASCADE;  -- drops the two FKs on it
ALTER TABLE app.alert_rules ADD PRIMARY KEY (tenant_id, rule_id);

-- ledger: alerts
ALTER TABLE ledger.sentinel_state DROP CONSTRAINT sentinel_state_pkey;
ALTER TABLE ledger.sentinel_state ADD PRIMARY KEY (tenant_id, rule_id, subject);
ALTER TABLE ledger.sentinel_state
    ADD FOREIGN KEY (tenant_id, rule_id) REFERENCES app.alert_rules (tenant_id, rule_id);

ALTER TABLE ledger.alerts DROP CONSTRAINT alerts_pkey;
ALTER TABLE ledger.alerts ADD PRIMARY KEY (tenant_id, alert_id);
ALTER TABLE ledger.alerts
    ADD FOREIGN KEY (tenant_id, rule_id) REFERENCES app.alert_rules (tenant_id, rule_id);
DROP INDEX ledger.ix_alerts_fired;
CREATE INDEX ix_alerts_tenant_fired ON ledger.alerts (tenant_id, fired_at DESC);

-- ledger: conversations
ALTER TABLE ledger.conversations DROP CONSTRAINT conversations_pkey CASCADE;  -- drops messages FK
ALTER TABLE ledger.conversations ADD PRIMARY KEY (tenant_id, session_id);
ALTER TABLE ledger.messages DROP CONSTRAINT messages_pkey;
ALTER TABLE ledger.messages ADD PRIMARY KEY (tenant_id, message_id);
ALTER TABLE ledger.messages DROP CONSTRAINT messages_session_id_seq_key;
ALTER TABLE ledger.messages ADD UNIQUE (tenant_id, session_id, seq);
ALTER TABLE ledger.messages
    ADD FOREIGN KEY (tenant_id, session_id) REFERENCES ledger.conversations (tenant_id, session_id);

-- ledger: analysis reports
ALTER TABLE ledger.analysis_reports DROP CONSTRAINT analysis_reports_pkey;
ALTER TABLE ledger.analysis_reports ADD PRIMARY KEY (tenant_id, workflow_id);
DROP INDEX ledger.ix_analysis_symbol_snapshot;
CREATE INDEX ix_analysis_tenant_symbol_snapshot
    ON ledger.analysis_reports (tenant_id, symbol, snapshot_date DESC);

-- trading
ALTER TABLE trading.proposals DROP CONSTRAINT proposals_pkey CASCADE;  -- drops orders FK
ALTER TABLE trading.proposals ADD PRIMARY KEY (tenant_id, proposal_id);
DROP INDEX trading.one_live_proposal_per_key;
CREATE UNIQUE INDEX one_live_proposal_per_key ON trading.proposals (tenant_id, proposal_key)
    WHERE state IN ('proposed', 'risk_checked', 'awaiting_approval', 'approved', 'submitted',
                    'partially_filled');

ALTER TABLE trading.orders DROP CONSTRAINT orders_pkey CASCADE;  -- drops transitions, fills FKs
ALTER TABLE trading.orders ADD PRIMARY KEY (tenant_id, client_order_id);
ALTER TABLE trading.orders
    ADD FOREIGN KEY (tenant_id, proposal_id) REFERENCES trading.proposals (tenant_id, proposal_id);

ALTER TABLE trading.order_transitions DROP CONSTRAINT order_transitions_pkey;
ALTER TABLE trading.order_transitions ADD PRIMARY KEY (tenant_id, client_order_id, seq);
ALTER TABLE trading.order_transitions
    ADD FOREIGN KEY (tenant_id, client_order_id) REFERENCES trading.orders (tenant_id, client_order_id);

ALTER TABLE trading.fills DROP CONSTRAINT fills_pkey;
ALTER TABLE trading.fills ADD PRIMARY KEY (tenant_id, fill_id);
ALTER TABLE trading.fills
    ADD FOREIGN KEY (tenant_id, client_order_id) REFERENCES trading.orders (tenant_id, client_order_id);

ALTER TABLE trading.positions DROP CONSTRAINT positions_pkey;
ALTER TABLE trading.positions ADD PRIMARY KEY (tenant_id, symbol);

ALTER TABLE trading.killswitch DROP CONSTRAINT killswitch_pkey;
ALTER TABLE trading.killswitch ADD PRIMARY KEY (tenant_id, id);

ALTER TABLE trading.killswitch_audit DROP CONSTRAINT killswitch_audit_pkey;
ALTER TABLE trading.killswitch_audit ADD PRIMARY KEY (tenant_id, audit_id);

ALTER TABLE trading.reconciliations DROP CONSTRAINT reconciliations_pkey;
ALTER TABLE trading.reconciliations ADD PRIMARY KEY (tenant_id, run_id);

-- ---------------------------------------------------------------- forced RLS on class T tables
DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'app.settings', 'app.watchlists', 'app.alert_rules', 'ledger.sentinel_state',
        'ledger.alerts', 'ledger.conversations', 'ledger.messages', 'ledger.analysis_reports',
        'trading.proposals', 'trading.orders', 'trading.order_transitions', 'trading.fills',
        'trading.positions', 'trading.killswitch', 'trading.killswitch_audit',
        'trading.reconciliations']
    LOOP
        EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %s '
            'USING (tenant_id = current_setting(''app.tenant_id'')::uuid) '
            'WITH CHECK (tenant_id = current_setting(''app.tenant_id'')::uuid)', t);
        EXECUTE format('COMMENT ON TABLE %s IS ''class: T''', t);
    END LOOP;
END
$$;

-- ---------------------------------------------------------------- classify every other table
-- S shared market and model data, P platform and infrastructure.
COMMENT ON TABLE app.users IS 'class: P';  -- legacy identity table; superseded by platform.users
COMMENT ON TABLE app.universes IS 'class: S';
COMMENT ON TABLE ledger.schema_migrations IS 'class: P';
COMMENT ON TABLE ledger.events IS 'class: S';
COMMENT ON TABLE ledger.config_versions IS 'class: S';
COMMENT ON TABLE ledger.snapshots IS 'class: S';
COMMENT ON TABLE ledger.forecasts IS 'class: S';
COMMENT ON TABLE ledger.evidence IS 'class: S';
COMMENT ON TABLE ledger.lr_tables IS 'class: S';
COMMENT ON TABLE ledger.belief_versions IS 'class: S';
COMMENT ON TABLE ledger.reliability IS 'class: S';
COMMENT ON TABLE ledger.tempering IS 'class: S';
COMMENT ON TABLE market.instruments IS 'class: S';
COMMENT ON TABLE market.corp_actions IS 'class: S';
COMMENT ON TABLE market.bars_1s IS 'class: S';
COMMENT ON TABLE market.bars_1m IS 'class: S';
COMMENT ON TABLE market.bars_1d IS 'class: S';
COMMENT ON TABLE market.features_1m IS 'class: S';
COMMENT ON TABLE market.features_1d IS 'class: S';
COMMENT ON TABLE docs.documents IS 'class: S';
COMMENT ON TABLE docs.document_chunks IS 'class: S';

-- ---------------------------------------------------------------- grants by class
DO $$
DECLARE r RECORD;
BEGIN
    FOR r IN
        SELECT n.nspname AS s, c.relname AS t, obj_description(c.oid, 'pg_class') AS cls
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p') AND NOT c.relispartition
          AND n.nspname IN ('app', 'ledger', 'market', 'docs', 'trading', 'tenant', 'platform')
    LOOP
        IF r.cls = 'class: T' THEN
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO stocksense_app', r.s, r.t);
        ELSIF r.cls = 'class: S' THEN
            EXECUTE format('GRANT SELECT ON %I.%I TO stocksense_app, stocksense_admin_ro', r.s, r.t);
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON %I.%I TO stocksense_shared', r.s, r.t);
        END IF;
    END LOOP;
END
$$;
-- audit log: the app appends and reads its own tenant's rows; nobody may change them
GRANT SELECT, INSERT ON platform.audit_log TO stocksense_app;
-- login and tenant lookups
GRANT SELECT ON platform.plans, platform.tenants, platform.users TO stocksense_app;
GRANT SELECT ON ALL TABLES IN SCHEMA platform TO stocksense_admin_ro;

GRANT USAGE ON SCHEMA app, ledger, market, docs, trading, tenant, platform
    TO stocksense_app, stocksense_shared, stocksense_admin_ro;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA platform, trading TO stocksense_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ledger, market, docs, app TO stocksense_shared;
GRANT USAGE ON SCHEMA public TO stocksense_app, stocksense_shared;
