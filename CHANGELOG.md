# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The project is pre-alpha and not versioned; entries are grouped under `Unreleased` until a release is cut.

## [Unreleased]

### Changed (multi-agent platform rescope, ADR 0023)
- StockSense is a multi-agent analysis platform and places no orders: trading package, routes, workflow, scripts,
  pages and reports removed; alert rules lose the holdings scope.
- Sample service and dev dashboard removed; unused modules removed.
- Trading, launch and multi-tenancy documents, and `REMAINING-WORK.md`, moved to `docs/archive/`.

### Added
- Public landing page listing real product capabilities.
- Issue templates, pull request template, `SECURITY.md` and this changelog.
- `REMAINING-WORK.md`: register of everything the docs specify that the code does not yet deliver.

### Added (tenancy foundation, REMAINING-WORK Area A)
- Migrations `0021` and `0022`: `platform` and `tenant` schemas, `tenant_id` on every class T table, per-tenant keys, forced row-level security, class comments on all tables, roles and grants by class.
- `packages/tenancy`: `TenantContext`, `with_tenant`, `tenant_key`, `TENANT_TABLES`.
- Integration tests that apply every migration to a scratch database and prove isolation as a restricted role; a CI job that fails if they skip.

### Changed
- Class T repositories, auditor jobs, workflows and gateway routers carry an explicit `TenantContext`. Workflow and proposal ids now include the tenant.
- Repository split into `backend/` (Python uv workspace) and `frontend/` (React app).
- README status, stack tables and test count brought in line with the code (20 migrations; PydanticAI and LiteLLM not used).
- CI workflows and build scripts reorganised for the new layout.

### Fixed
- Form control contrast and feed-dot colour in the frontend.
