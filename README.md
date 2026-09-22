# StockSense

A real-time, multi-agent finance bot for Indian equities that analyses the market as it moves,
models uncertainty explicitly, reasons from traceable evidence, and learns from scoring its own
past forecasts.

This repository is being built phase by phase against the plan in **[`docs/`](docs/README.md)**.
Start there — it indexes the PRD, architecture, technical requirements, and the phase-00-through-08
build plan.

## Status

Bootstrapping (Phase 00). No runtime services exist yet. See `docs/PHASE-00-research-and-bootstrap.md`
for the current phase's scope and acceptance criteria.

## Repository layout

| Path | Purpose |
|---|---|
| `docs/` | PRD, architecture, TRD, phase guides, ADRs, research notes |
| `packages/` | Shared libraries (`schemas`, `domain`, `clock`, `events`, `data_access`, `llm_client`, `config`, `observability`) |
| `services/` | Runtime services, added per phase |
| `workflows/` | Durable workflow definitions (Temporal) |
| `pipelines/` | Batch/training/backfill pipelines (Dagster) |
| `replay/` | Deterministic replay/backtest harness |
| `web/` | Browser client |
| `infra/` | Docker Compose, migrations, Grafana dashboards, scripts |
| `tests/` | Unit, integration, replay, property, fault, and load tests |
| `archive/legacy-app/` | The original FastAPI/React prototype — retired, kept for reference only |

## Development

```bash
make setup       # install the workspace
make lint        # ruff check + format check
make typecheck   # mypy strict
make test        # pytest
make up / down   # local infra via docker compose
```

## Disclaimer

StockSense is a personal research and learning project. Its outputs are not investment advice.
