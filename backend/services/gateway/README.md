# stocksense_gateway

StockSense API gateway v0: dashboard, stock page, watchlist, system status (PHASE-02 §6.8).

Location: `backend/services/gateway` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `auth.py` | JWT auth for the single StockSense user (TRD §7.1, PHASE-02 §6.8.1). |
| `main.py` | API gateway v0 entrypoint (PHASE-02 §6.8): `/v1/dashboard`, `/v1/stocks/{symbol}`, `/v1/watchlist`, `/v1/system/status`, plus `/healthz`, `/readyz`, `/metrics`. |
| `routers/__init__.py` | API gateway v0 routers (TRD §7.1, PHASE-02 §6.8). |
| `routers/alerts.py` | Alert rules and fired alerts (PHASE-06 §6.3). A rule is validated before it is stored, so a malformed rule is rejected with a clear message instead of failin... |
| `routers/analysis.py` | Deep analysis as a durable Temporal workflow (PHASE-06 §6.1). Starting an analysis for a snapshot that already has a run returns that run, which is the cache... |
| `routers/auth.py` | POST /v1/auth/login: exchanges the single user's password for a JWT (TRD §7.1's "JWT auth for single user, credentials in secrets"). Not covered by `require_... |
| `routers/calibration.py` | GET /v1/calibration - rolling and all-history calibration of every model against its resolved forecasts (PHASE-03 §6.11). Computed from the ledger on each re... |
| `routers/chat.py` | Chat (PHASE-05 §6.9): one session per conversation, and each message answered by streaming Server-Sent Events. |
| `routers/dashboard.py` | GET /v1/dashboard (TRD §7.1). |
| `routers/screener.py` | GET /v1/screener - the symbols with the strongest re-rating and de-rating beliefs at one horizon, each with the reasons it ranks there (PHASE-04 §6.7). |
| `routers/stocks.py` | GET /v1/stocks/{symbol} - quote, bars and open forecasts (TRD §7.1; evidence and beliefs are added by later phases). |
| `routers/system.py` | GET /v1/system/status (TRD §7.1). |
| `routers/trading.py` | Paper-trading API (PHASE-07 §6.7). Nothing here can send a live order. Approval and rejection are signals to the proposal's workflow, so the state machine st... |
| `routers/watchlist.py` | GET/PUT /v1/watchlist (TRD §7.1). |
| `sse.py` | Server-Sent Events wire format, shared by every SSE endpoint (chat, deep-analysis progress). |

## Tests

From `backend/`:

```bash
uv run pytest services/gateway/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/gateway/Dockerfile .`

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
