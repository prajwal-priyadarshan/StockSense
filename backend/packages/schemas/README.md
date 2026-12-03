# stocksense_schemas

StockSense schemas package: the event envelope and every event payload's Pydantic schema.

Location: `backend/packages/schemas` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `api_models.py` | REST API request/response models for the gateway v0 (TRD §7.1, PHASE-02 §6.8). |
| `compat.py` | Breaking-change detection between two JSON Schema exports (TRD §6.4). |
| `config_events.py` | `config.changed` payload (TRD §6.2) — emitted whenever a runtime-tunable setting changes. |
| `drift_events.py` | `drift.detected` payload (TRD §6.2): raised by the Auditor when a model's interval coverage stays outside tolerance for consecutive windows. |
| `envelope.py` | The event envelope every StockSense event shares (TRD §6.1, ARCHITECTURE §3.6). |
| `export.py` | Export/check committed JSON Schemas for every registered event payload (TRD §6.4). |
| `forecast_events.py` | Forecast lifecycle payloads (TRD §6.2): `forecast.issued` when an EOD forecast is made and `forecast.resolved` when its maturity close is known and it has be... |
| `market_events.py` | Market data event payloads (TRD §6.2, PHASE-02). |
| `registry.py` | Registry of every known event payload type, keyed by `event_type` (TRD §6.4, schema evolution). |
| `sample_events.py` | Test-only events (`sample.created` / `sample.processed`) proving the platform pattern end-to-end (PHASE-01 §6.11): a producer emits `sample.created`, `servic... |
| `view_events.py` | `view.subscriptions` payload (PHASE-02 §6.7.4): drives the tick ingestor's dynamic subscriptions — symbols currently being viewed join the desired subscripti... |

## Tests

From `backend/`:

```bash
uv run pytest packages/schemas/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
