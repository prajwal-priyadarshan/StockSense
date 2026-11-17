"""The class T table registry shared by the export job, the deletion job and the isolation tests
(MULTI-TENANCY §3). A new class T table must be added here AND get `tenant_id`, forced RLS and a
class comment in its migration; `tests/integration/test_tenancy_schema.py` fails otherwise."""

from __future__ import annotations

# Tenant-owned tables (class T, and class J rows that are tenant-owned).
TENANT_TABLES: tuple[str, ...] = (
    "app.settings",
    "app.watchlists",
    "app.alert_rules",
    "ledger.sentinel_state",
    "ledger.alerts",
    "ledger.conversations",
    "ledger.messages",
    "ledger.analysis_reports",
    "trading.policies",
    "trading.proposals",
    "trading.orders",
    "trading.order_transitions",
    "trading.fills",
    "trading.positions",
    "trading.killswitch",
    "trading.killswitch_audit",
    "trading.reconciliations",
)
