# stocksense_push

StockSense push gateway: WebSocket sessions, conflation, resync (PHASE-02 §6.7).

Location: `backend/services/push` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `conflation.py` | Per-channel conflation buffer (PHASE-02 §6.7.2): only the latest message per channel survives between flushes, so a slow client falls behind gracefully — it... |
| `handlers.py` | Push gateway connection handling: parses client protocol messages against a session, and emits `view.subscriptions` so the tick ingestor subscribes to symbol... |
| `main.py` | Push gateway entrypoint (PHASE-02 §6.7): WebSocket endpoint with subscribe/unsubscribe/ping, the `live:{symbol}` -> conflation -> WebSocket relay (`QuoteRela... |
| `protocol.py` | WebSocket protocol messages (TRD §7.3). |
| `relay.py` | Push gateway relay: `live:{symbol}` Redis pub/sub -> per-session conflation -> WebSocket flush (PHASE-02 §6.7.2-§6.7.3). |
| `sessions.py` | WebSocket session registry: per-connection channel subscriptions and monotonic sequence numbers (PHASE-02 §6.7.1, TRD §7.3). |

## Tests

From `backend/`:

```bash
uv run pytest services/push/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/push/Dockerfile .`

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
