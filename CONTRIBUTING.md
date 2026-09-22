# Contributing to StockSense

## Setup

```bash
uv sync --all-packages
uv run pre-commit install
detect-secrets scan > .secrets.baseline   # first-time only, then commit the file
```

## Workflow

- Read `docs/README.md` before touching anything — it is the canonical guide and links to the
  PRD, architecture, technical requirements, and the phase-by-phase build plan.
- Build phase by phase (`docs/PHASE-00-*.md` … `docs/PHASE-08-*.md`). Do not skip ahead; each
  phase's outputs are the next phase's prerequisites.
- Record any significant technical decision as an ADR in `docs/adr/` (template in `docs/TRD.md` §17)
  before implementing it.
- One logical change per commit/PR. Keep changes small and reviewed.

## Engineering rules (apply to all code)

- Code computes, LLMs interpret — no LLM output is ever used as a number in a calculation.
- Never read the system clock directly; always use the injected `Clock` (`packages/clock`).
- Every event consumer must be idempotent.
- Every stored fact is bitemporal (`valid_time` + `known_time`).
- Every workflow run pins a data snapshot.

## Before opening a PR

- `make lint && make typecheck && make test` pass locally.
- New events have versioned schemas in `packages/schemas` and are listed in the event catalogue.
- No secrets committed; `.env.example` updated for any new configuration.
- Relevant phase README's "Outcome log" updated if you completed acceptance criteria.
