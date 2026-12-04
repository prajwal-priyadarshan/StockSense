# stocksense_observability

StockSense observability package: structured logging, tracing, metrics and health helpers.

Location: `backend/packages/observability` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `health.py` | Health/readiness helpers, framework-agnostic so any service's `/healthz` and `/readyz` can use them (PHASE-01 §6.3.4). |
| `logging.py` | Structured JSON logging (PHASE-01 §6.3.1). |
| `metrics.py` | Prometheus metrics helpers, exposed over a standard `/metrics` endpoint (PHASE-01 §6.3.3). |
| `tracing.py` | OpenTelemetry tracer setup, exporting to the collector (PHASE-01 §6.3.2, ARCHITECTURE §11). |

## Tests

From `backend/`:

```bash
uv run pytest packages/observability/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
