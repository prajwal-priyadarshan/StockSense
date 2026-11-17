# ADR 0013: Tenancy model

Status: proposed (recommendation; the owner accepts or amends)
Date: 2026-11-16

Context: The target product serves several tenants from one deployment. Shared market data, beliefs and
forecasts (class S) are identical for everyone; watchlists, alerts, conversations, proposals and orders
(class T) are private. See `docs/MULTI-TENANCY.md` §1 for the rationale. Today no table has a
`tenant_id`; the gateway issues a JWT for one fixed user.

Decision: **One database and one schema set, with `tenant_id uuid NOT NULL` on every class T table and
PostgreSQL row-level security enabled and forced.** The application connects as a role that owns no table
and has no `BYPASSRLS`. Each transaction runs `SET LOCAL app.tenant_id`; the policy reads the setting
without `missing_ok`, so an unset context raises instead of returning rows.

Alternatives considered:
- Schema per tenant: strong separation, but migrations multiply by tenant count and class S joins get awkward.
- Database per tenant: strongest isolation, highest cost and operations load; far beyond a one-person project.

Consequences: Isolation depends on policy correctness, so a migration lint (every class T table has
`tenant_id`, forced RLS, both policy clauses, a class comment) and a two-tenant isolation suite are
blocking CI checks. Indexes on class T tables lead with `tenant_id`. Escape hatch: a tenant that later needs
physical isolation is moved to its own database by exporting its rows (the export job already walks
`TENANT_TABLES`).

Verification notes: Confirm the chosen pooler preserves `SET LOCAL` per transaction (PHASE-01 §13). A
transaction-pooling mode without this guarantee must not be used.
