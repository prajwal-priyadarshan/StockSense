# stocksense_tenancy

StockSense tenancy package: TenantContext, with_tenant, tenant_key and TENANT_TABLES.

Location: `backend/packages/tenancy` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `context.py` | The tenant context: who is acting, for which tenant, and with what limits (MULTI-TENANCY §4). |
| `db.py` | The transaction helper that makes row-level security work (ADR-0013). |
| `keys.py` | Tenant-scoped cache keys (MULTI-TENANCY §6). The only place a `t:` key is built. |
| `registry.py` | The class T table registry shared by the export job, the deletion job and the isolation tests (MULTI-TENANCY §3). A new class T table must be added here AND... |

## Tests

From `backend/`:

```bash
uv run pytest packages/tenancy/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
