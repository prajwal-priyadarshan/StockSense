# stocksense_sample

StockSense sample service - a throwaway proof of the platform pattern (PHASE-01 §6.11).

Location: `backend/services/sample` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `handlers.py` | Sample service business logic (PHASE-01 §6.11): consume `sample.created`, write a row to `ledger.events`, emit `sample.processed`. Proves the platform patter... |
| `main.py` | Sample service entrypoint (PHASE-01 §6.11): wires the platform packages together and exposes `/healthz`, `/readyz`, `/metrics`. |

## Tests

From `backend/`:

```bash
uv run pytest services/sample/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/sample/Dockerfile .`

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
