# ADR 0002: Pinned stack versions

Status: proposed — **blocked on `docs/research/tooling.md`**
Date: 2026-09-22

Context: `TRD.md` §2 intentionally leaves versions unpinned pending Phase 00 research. Every
service will depend on these pins via the uv workspace lockfile.

Decision: Not yet made. Populate `docs/research/tooling.md` with current stable version, licence,
and maintenance status for every tool in TRD §2, then fill in the version table below and accept
this ADR.

| Tool | Pinned version |
|---|---|
| Python | 3.11.x (TBD patch) |
| FastAPI / Uvicorn | TBD |
| Pydantic | v2, TBD minor |
| Redpanda | TBD |
| Temporal Python SDK | TBD |
| PostgreSQL / TimescaleDB | TBD |
| pgvector | TBD |
| Redis | TBD |
| MLflow | TBD |
| Dagster | TBD |
| LiteLLM | TBD |
| PydanticAI | TBD |

Alternatives considered: N/A — this ADR records facts, not a design choice.

Consequences: CI and lockfiles are not reproducible until this is filled in; treat as a hard
prerequisite before any service code is written.

Verification notes: See `docs/research/tooling.md`.
