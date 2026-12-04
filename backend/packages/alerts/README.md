# stocksense_alerts

StockSense Sentinel: alert rules, edge-triggered firing, cooldowns and dedup (PHASE-06).

Location: `backend/packages/alerts` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `sentinel.py` | The Sentinel: alert rules that fire on a crossing, not on a level (PHASE-06 §6.3). |

## Tests

From `backend/`:

```bash
uv run pytest packages/alerts/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
