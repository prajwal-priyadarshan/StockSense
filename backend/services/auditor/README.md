# stocksense_auditor

StockSense Auditor: the end-of-day forecast lifecycle (PHASE-03 §6.7-6.8).

Location: `backend/services/auditor` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `beliefs.py` | Belief engine, run point in time for one trading day (PHASE-04 §6.1-6.5). |
| `eod.py` | The end-of-day cycle (PHASE-03 §6.7-6.8, PHASE-04 beliefs): issue, believe, resolve, aggregate, detect drift. |
| `forecast_io.py` | Conversions between quant forecasts and the forecast ledger rows (shared by the EOD job and the belief engine, so neither has to import the other). |
| `sentinel_job.py` | Run the Sentinel over the latest beliefs (PHASE-06 §6.3). Metrics are `belief.<scenario>.<h>` for each symbol. Each rule keeps its state per symbol, so an al... |

## Tests

From `backend/`:

```bash
uv run pytest services/auditor/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
