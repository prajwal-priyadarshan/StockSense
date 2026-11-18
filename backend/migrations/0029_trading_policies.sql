-- Per-tenant trading policy (REMAINING-WORK H-03, H-04). One row per tenant. Trading is OFF unless
-- a row says otherwise: a tenant with no row cannot trade, which is the safe default for every
-- workspace created after this one. The owner workspace is seeded as enabled because it has been
-- running the paper-trading flow all along.
--
-- `limits` overrides RiskLimits field by field and is validated against platform maxima in code
-- before it is stored. `disclosure_acknowledged_at` records that the owner accepted the risk
-- disclosure, which enabling trading requires.
CREATE TABLE trading.policies (
    tenant_id UUID PRIMARY KEY DEFAULT current_setting('app.tenant_id')::uuid
        REFERENCES platform.tenants (tenant_id),
    trading_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    disclosure_acknowledged_at TIMESTAMPTZ,
    limits JSONB NOT NULL DEFAULT '{}'::jsonb,
    version INT NOT NULL DEFAULT 1,
    updated_by UUID,
    updated_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE trading.policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE trading.policies FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON trading.policies
    USING (tenant_id = current_setting('app.tenant_id')::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);
COMMENT ON TABLE trading.policies IS 'class: T';

INSERT INTO trading.policies (tenant_id, trading_enabled, disclosure_acknowledged_at)
SELECT tenant_id, TRUE, now() FROM platform.tenants
WHERE tenant_id = '00000000-0000-0000-0000-00000000de7a';

SELECT platform.apply_class_grants();
