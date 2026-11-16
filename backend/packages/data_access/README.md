# stocksense_data_access

StockSense data-access package: Postgres, bitemporal repositories, Redis, and object store.

Location: `backend/packages/data_access` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `alerts_repo.py` | Sentinel rules, per-subject state and fired alerts (PHASE-06 §6.3). |
| `bars_repo.py` | Bars repository: writes/reads OHLCV bars in TimescaleDB (`market.bars_1s/1m/1d`) - PHASE-02 §6.6. |
| `belief_hot_copy.py` | Belief hot copy over Redis: `belief:{symbol}:{horizon}` hash (PHASE-04 §6.4, TRD §8.5; wired 2026-10-13). |
| `belief_repo.py` | Persistence for the belief engine (`ledger.evidence`, `ledger.lr_tables`, `ledger.belief_versions`, `ledger.reliability`, `ledger.tempering`; PHASE-04 §6.1-6... |
| `bitemporal.py` | Bitemporal repository helpers (ARCHITECTURE §3.3, TRD §8.2). |
| `conversations_repo.py` | Chat sessions and messages (`ledger.conversations`, `ledger.messages`; PHASE-05 §6.9). |
| `documents_repo.py` | Persistence for the document pipeline: `docs.documents`, `docs.document_chunks` (PHASE-05 §6.2, V11). |
| `forecasts_repo.py` | Persistence for issued and resolved forecasts (`ledger.forecasts`, PHASE-03 §6.7-6.8). |
| `instruments_repo.py` | Instrument master repository (`market.instruments`) - PHASE-02 §6.2. Bitemporal: corrections insert a new row rather than updating in place (ARCHITECTURE §3.3). |
| `live_state.py` | Live hot-state helpers over Redis: `live:{symbol}` hash + pub/sub (TRD §8.5, PHASE-02 §6.5.5). |
| `objectstore.py` | Object store client over an S3-compatible endpoint (MinIO in dev) — PHASE-01 §6.7.4. |
| `postgres.py` | Async PostgreSQL connection pool and transaction helper (PHASE-01 §6.7.1). |
| `redis.py` | Redis client wrapper: hashes, sorted sets, pub/sub, locks and idempotency keys (TRD §8.5, PHASE-01 §6.7.3). |
| `trading_repo.py` | Paper-trading persistence (`trading.*`, PHASE-07). Writes are idempotent where a retry could repeat them: proposals and orders are keyed by deterministic ids... |
| `universes_repo.py` | Universe repository (`app.universes`) - PHASE-02 §6.2.3. Insert-only versioned symbol lists: publishing a new list is a new `version` row, never an edit. |
| `watchlist_repo.py` | Watchlist repository (`app.watchlists`) - TRD §8.1, PHASE-02 §6.8 `/v1/watchlist`. |

## Tests

From `backend/`:

```bash
uv run pytest packages/data_access/tests
```

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
