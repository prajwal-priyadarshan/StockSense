# stocksense_config

StockSense config package: typed environment settings and versioned runtime config.

Location: `backend/packages/config` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `runtime_config.py` | Runtime-tunable configuration, versioned bitemporally (PHASE-01 §6.2.3, TRD §4). |
| `settings.py` | Typed application settings, loaded from the environment and `.env` (TRD §4, PHASE-01 §6.2.1). |

## Tests

From `backend/`:

```bash
uv run pytest packages/config/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
