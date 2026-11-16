# stocksense_stream_engine

StockSense stream engine: bars, streaming features, and anomaly signals (PHASE-02 §6.5).

Location: `backend/services/stream_engine` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `bar_builder.py` | Per-symbol bar builder: aggregates ticks into fixed-interval bars, closing by event time (PHASE-02 §6.5.1-2) — never by wall-clock polling, so the exact same... |
| `features/__init__.py` | Streaming feature computations (PHASE-02 §6.5.3) — pure functions/small stateful windows, never touching I/O, so they're trivially unit-testable against refe... |
| `features/range.py` | Range expansion and gap-vs-previous-close (PHASE-02 §6.5.3). |
| `features/realized_vol.py` | Rolling realized volatility from a fixed-size window of log returns (PHASE-02 §6.5.3). |
| `features/returns.py` | Log return between consecutive bar closes (PHASE-02 §6.5.3). |
| `features/volume_profile.py` | Volume z-score against a time-of-day profile computed from backfilled minute bars (PHASE-02 §6.5.3). |
| `features/vwap.py` | Deviation of price from VWAP (PHASE-02 §6.5.3). |
| `handlers.py` | Stream-engine tick handler: bar building -> features -> writers/live state (PHASE-02 §6.5). |
| `main.py` | Stream engine entrypoint (PHASE-02 §6.5): consumes `market.ticks`, builds bars/features, and exposes `/healthz`, `/readyz`, `/metrics`. |
| `signals.py` | Anomaly signal detection: threshold crossings on streaming features (PHASE-02 §6.5.4). Each detected crossing maps directly onto a `market.signals` payload's... |
| `state_store.py` | Restore rolling feature state from TimescaleDB after a restart (PHASE-02 §6.5.6) — so a restarted stream engine doesn't have to wait for its windows to refil... |
| `writers.py` | TimescaleDB writers for finalized bars and computed features (PHASE-02 §6.6.1). Thin wrappers over `packages/data_access` repositories, named for what the st... |

## Tests

From `backend/`:

```bash
uv run pytest services/stream_engine/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/stream_engine/Dockerfile .`

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
