# ADR 0001: Monorepo and packaging

Status: proposed
Date: 2026-09-22

Context: StockSense is a Python monorepo with several shared packages (`schemas`, `domain`,
`clock`, `events`, `data_access`, `llm_client`, `config`, `observability`) and per-phase services
that all depend on them. We need one workspace tool and one directory layout that every later
phase builds services into.

Decision: Use **uv workspaces**. Root `pyproject.toml` declares `[tool.uv.workspace]` with
`members = ["packages/*", "services/*"]`. Each package/service is its own `pyproject.toml` with a
`src/<name>` layout. Directory layout follows `ARCHITECTURE.md` §14 / `PHASE-00` §7
(`packages/`, `services/`, `workflows/`, `pipelines/`, `replay/`, `web/`, `infra/`, `tests/`).

Alternatives considered:
- Poetry workspaces — mature, but multi-package workspace support is weaker than uv's native
  workspace model and resolution is noticeably slower on a monorepo this size.
- Separate repos per service — rejected: shared packages (schemas, clock, domain) would need
  independent versioning and publishing overhead this project doesn't need at this stage.

Consequences: All tooling (Makefile, CI, pre-commit) is written against `uv`. Adding a new
package/service means adding a `pyproject.toml` under `packages/` or `services/` — no separate
registration step.

Verification notes: Confirm current `uv` stable version and any workspace-glob edge cases in
`docs/research/tooling.md` before treating this as accepted.
