# stocksense_auditor

StockSense Auditor: the end-of-day forecast lifecycle (PHASE-03 §6.7-6.8).

Location: `backend/services/auditor` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `beliefs.py` | Belief engine, run point in time for one trading day (PHASE-04 §6.1-6.5). |
| `checklist.py` | The pre-session checklist (PHASE-08 §9). It reports ready only when every required check passes, and it names each failing check, so a day never starts on a... |
| `eod.py` | The end-of-day cycle (PHASE-03 §6.7-6.8, PHASE-04 beliefs): issue, believe, resolve, aggregate, detect drift. |
| `forecast_io.py` | Conversions between quant forecasts and the forecast ledger rows (shared by the EOD job and the belief engine, so neither has to import the other). |
| `reconciliation.py` | Position reconciliation (PHASE-07 §6.5). Positions are rebuilt from the fills in the ledger and compared with the stored positions. Any difference is recorde... |
| `sentinel_job.py` | Run the Sentinel over the latest beliefs (PHASE-06 §6.3). Metrics are `belief.<scenario>.<h>` for each symbol. Each rule keeps its state per symbol, so an al... |
| `trading_job.py` | Turn the latest beliefs into trade proposals, risk-check them, and store them (PHASE-07 §6.1). |

## Tests

From `backend/`:

```bash
uv run pytest services/auditor/tests
```

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
