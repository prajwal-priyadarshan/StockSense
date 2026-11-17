# ADR 0019: Deep-analysis cache sharing across tenants

Status: proposed (recommendation)
Date: 2026-11-16

Context: A deep analysis of a symbol at a snapshot is expensive. If the inputs are only class S data, two
tenants asking the same question get the same answer.

Decision: Cache by `(symbol, snapshot_id, analysis_version)`. **A result built only from class S inputs may be
shared across tenants. Any run that reads tenant data (holdings, watchlist context, a tenant's own chat) is
cached per tenant and never reused for another.** Tenant-specific text is generated in a separate step after
the shared core. Usage and cost are attributed to the requesting tenant, even on a cache hit.

Alternatives considered: no sharing (simple, costs LLM budget); sharing everything (leak risk).

Consequences: The prompt builder takes a `TenantContext` and refuses inputs from two tenants; a test asserts a
tenant-input task never hits another tenant's cache entry (MULTI-TENANCY §10).
