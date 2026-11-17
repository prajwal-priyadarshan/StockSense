# stocksense_tick_ingest

StockSense tick ingestor: broker WebSocket connection, normalisation, gap detection
(PHASE-02 §6.4).

Location: `backend/services/tick_ingest` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `archive.py` | Raw tick archive: batches ticks and periodically flushes them to the object store (PHASE-02 §6.4.6). Optional — only needed for tick-level replay/audit beyon... |
| `broker_auth.py` | Broker login flow and encrypted access-token storage (PHASE-02 §6.1). |
| `connection_manager.py` | KiteTicker WebSocket connection manager (PHASE-02 §6.4.1). |
| `feed_factory.py` | Selects and builds the live tick feed for the configured market-data provider (ADR-0012). |
| `feed_status.py` | Publishes broker feed health to the `status:feed` hash (PHASE-02 §6.1.2, §6.4.5). The gateway's `/v1/system/status` reads `status` from it; `updated_at` lets... |
| `gap_detector.py` | Gap detection: no tick for an actively-traded instrument for longer than a threshold during the session (PHASE-02 §6.4.4). Driven entirely by explicit timest... |
| `handlers.py` | Tick ingestor pipeline: normalise -> archive -> publish `market.ticks`, tracking gaps (PHASE-02 §6.4). |
| `main.py` | Tick ingestor entrypoint (PHASE-02 §6.4): connects to the broker feed, normalises and publishes ticks, detects gaps, and exposes `/healthz`, `/readyz`, `/met... |
| `normaliser.py` | Normalises a KiteTicker tick dict into a `TickPayload` (PHASE-02 §6.4.3). |
| `subscription_manager.py` | Subscription diffing: desired = universe ∪ watchlist ∪ currently-viewed symbols (PHASE-02 §6.4.2). |
| `subscription_sync.py` | Applies the desired subscription set to the live feed (PHASE-02 §6.4.2). |

## Tests

From `backend/`:

```bash
uv run pytest services/tick_ingest/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/tick_ingest/Dockerfile .`

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
