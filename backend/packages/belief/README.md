# stocksense_belief

StockSense belief engine: pure evidence, likelihood-ratio and update logic (PHASE-04).

Location: `backend/packages/belief` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `challenges.py` | Applying Skeptic challenges to the belief inputs (TRD §10 step 4). |
| `engine.py` | The belief update rule (ARCHITECTURE §6.2, TRD §10 steps 1-2). |
| `evidence.py` | Evidence types and the deterministic producers that turn daily bars into transition events (PHASE-04 §6.1 and §6.3). |
| `lr.py` | Likelihood-ratio tables per evidence key, horizon and scenario (PHASE-04 §6.2). |
| `no_edge.py` | No-edge conditions (ARCHITECTURE §6.5). A belief that trips any of these is shown as "no edge" with its reasons, so the product says so instead of presenting... |
| `publisher.py` | Rate-limited publishing of belief updates (PHASE-04 §6.4.6, ARCHITECTURE §6.4). |
| `reliability.py` | Reliability weights per evidence source (PHASE-04 §6.5, TRD §10). |
| `tempering.py` | Global tempering tau (TRD §10): fitted on resolved beliefs by minimising mean log score. |

## Tests

From `backend/`:

```bash
uv run pytest packages/belief/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
