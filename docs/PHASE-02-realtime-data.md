# Phase 02 — Real-Time Data

| Field | Value |
|---|---|
| Depends on | Phase 01 |
| Unlocks | Phase 03 |
| Release | R0 — Plumbing |
| Demo at end | During market hours, a minimal web page shows live prices and live indicators for your watchlist, updating in under a second; minute bars accumulate in TimescaleDB; historical daily and minute bars are backfilled; every session is being recorded for replay |

---

## 1. Goal

Get live and historical market data flowing reliably through the system and into the browser:
tick ingestion, bar building, streaming features, the push gateway, and a dashboard snapshot API.

## 2. Why this phase exists

Everything above depends on clean, timely, point-in-time market data. This phase also starts
recording live sessions, which become the replay datasets for all later model and belief work.

## 3. Prerequisites

- [ ] Phase 01 acceptance criteria met.
- [ ] V2, V3, V4, V14 answered (feed limits, token lifecycle, feed granularity, session times).
- [ ] ADR 0009 (universe tier) accepted.
- [ ] Kite Connect app created; API key/secret stored as secrets.

## 4. Scope

**In scope**
- Instrument master sync.
- Price Scout: historical daily and minute bars backfill, corporate actions.
- Tick ingestor with dynamic subscriptions, reconnects, gap detection and backfill.
- Stream engine: 1 s and 1 min bars, streaming features, anomalies (no regime model yet).
- TimescaleDB writers, continuous aggregates.
- Redis hot state for quotes/indicators.
- Push gateway (WebSocket) with conflation.
- API gateway v0: `/v1/dashboard`, `/v1/stocks/{symbol}` (quote + bars only), `/v1/watchlist`,
  `/v1/system/status`.
- Minimal test web page.
- Live session recorder running every market day.

**Out of scope**
- Regime models, forecasts, evidence, beliefs, agents.

## 5. Architecture slice

Tick ingestor (§4.5), Stream engine (§4.5, without regime), Push gateway (§4.2), API gateway (§4.2,
partial), Price Scout (§4.6), Redis and TimescaleDB (§4.8), flows 5.1 and 5.2 (partial).

## 6. Step-by-step instructions

### 6.1 Broker auth and token lifecycle
1. Implement a login helper that completes the broker's login flow and stores the access token
   encrypted (token lifetime per V3).
2. Scheduled token health check before market open; if invalid, raise a `status:feed=auth_required`
   and notify (in-app later; log/alert now).
3. Never log tokens or secrets.

### 6.2 Instrument master
1. Daily job downloads the instrument list, stores `market.instruments` bitemporally
   (instrument token, trading symbol, exchange, segment, lot size, tick size, ISIN if available).
2. Map watchlist symbols → instrument tokens.
3. Universe definitions (`watchlist`, `nifty50`, `nifty500`) stored as versioned lists.

### 6.3 Price Scout (historical)
1. Backfill daily bars for the universe for a configurable lookback (limits per V1/V2).
2. Backfill minute bars for as much history as allowed (for intraday seasonality in Phase 03).
3. Corporate actions (splits, bonuses, dividends) → `market.corp_actions`; adjustment factors
   applied in a view, raw bars kept unadjusted.
4. Publish `market.bars.1d` for backfilled data with correct `valid_time` and `known_time`
   (for historical backfill, `known_time` = end of that bar's session so replays stay honest).

### 6.4 Tick ingestor
1. Connection manager: one or more broker WebSocket connections within limits (V2).
2. Subscription manager: desired set = universe tier ∪ watchlist ∪ currently viewed symbols
   (from `view.subscriptions` events emitted by the push gateway). Diff and apply.
3. Normalise ticks → `market.ticks` (TRD §6.2), keyed by symbol.
4. Gap detection: if no tick for an actively traded instrument for > threshold during session,
   emit `market.gap.detected`; after reconnect, backfill minute bars for the gap via REST.
5. Feed status in Redis `status:feed` (`connected`, `degraded`, `down`, `auth_required`).
6. Optional raw tick archive: batch ticks to Parquet in the object store every N minutes.

### 6.5 Stream engine (part 1)
1. Per-symbol state machine: current 1 s bar, current 1 min bar, rolling windows.
2. Bar closing by event time via Clock; grace window for late ticks; `is_final` flag.
3. Streaming features per 1 min bar: log return, rolling realized volatility (several windows),
   VWAP and deviation, volume z-score vs time-of-day profile (profile computed from backfilled
   minute bars), range expansion, gap vs previous close.
4. Anomaly signals → `market.signals` (e.g. volume z-score > threshold, range expansion > threshold).
5. Redis `live:{symbol}` updated on each tick (throttled) with quote + latest indicators; publish on
   pub/sub channel.
6. On restart, restore rolling windows from TimescaleDB.

### 6.6 TimescaleDB
1. Writers for `bars_1m`, `bars_1d`, `bars_1s` (short retention), `features_1m`.
2. Continuous aggregates: 5 m, 15 m, 1 h.
3. Compression and retention policies per ADR.

### 6.7 Push gateway
1. WebSocket endpoint; session registry; subscribe/unsubscribe protocol (TRD §7.3).
2. Per-connection latest-state buffer per channel; flush every `PUSH_CONFLATION_MS`.
3. Monotonic `seq` per connection; `resync_required` when buffer overflow or gap.
4. Emit `view.subscriptions` so the tick ingestor subscribes to symbols users are viewing.
5. Heartbeat/ping; idle timeout.

### 6.8 API gateway v0
1. JWT auth for single user (credentials in secrets).
2. Endpoints listed in scope; `/v1/dashboard` reads Redis hot state + Postgres watchlist and
   returns a `seq` baseline.
3. `/v1/system/status`: feed status, market session, source health.

### 6.9 Minimal web page
A single static page (in `web/`) that logs in, loads `/v1/dashboard`, opens the WebSocket, and
renders a table of watchlist symbols with LTP, change, volume z-score and realized vol, plus a
connection/market status indicator. Purely functional.

### 6.10 Session recorder
Schedule the Phase 01 recorder to capture `market.ticks`, `market.bars.*`, `market.signals` every
session into dated datasets with manifests. These are your replay datasets from now on.

### 6.11 Observability
1. `tick_to_screen_seconds`: stamp `recv_ts` at ingestor, carry through, measure at push
   gateway flush (server-side proxy for screen latency).
2. Dashboard "Real-time latency": tick rate, lag, tick-to-push latency p50/p95/p99, WS connections,
   conflation drops, feed status timeline.

## 7. File structure added in this phase

```
services/
├── tick_ingest/
│   ├── main.py
│   ├── broker_auth.py
│   ├── connection_manager.py
│   ├── subscription_manager.py
│   ├── normaliser.py
│   ├── gap_detector.py
│   ├── archive.py
│   └── Dockerfile
├── stream_engine/
│   ├── main.py
│   ├── bar_builder.py
│   ├── features/
│   │   ├── returns.py
│   │   ├── realized_vol.py
│   │   ├── vwap.py
│   │   ├── volume_profile.py
│   │   └── range.py
│   ├── signals.py
│   ├── state_store.py
│   ├── writers.py
│   └── Dockerfile
├── scouts/
│   └── price/
│       ├── main.py
│       ├── instruments.py
│       ├── backfill_daily.py
│       ├── backfill_minute.py
│       ├── corp_actions.py
│       └── Dockerfile
├── push/
│   ├── main.py
│   ├── sessions.py
│   ├── protocol.py
│   ├── conflation.py
│   └── Dockerfile
└── gateway/
    ├── main.py
    ├── auth.py
    ├── routers/
    │   ├── dashboard.py
    │   ├── stocks.py
    │   ├── watchlist.py
    │   └── system.py
    └── Dockerfile
packages/
├── schemas/src/stocksense_schemas/   market_events.py, view_events.py, api_models.py
├── domain/src/stocksense_domain/     instruments.py, bars.py, universe.py
└── data_access/src/stocksense_data/  bars_repo.py, instruments_repo.py, live_state.py
infra/
├── migrations/
│   ├── 0006_instruments_and_universe.sql
│   ├── 0007_bars_features_hypertables.sql
│   ├── 0008_continuous_aggregates.sql
│   └── 0009_corp_actions.sql
└── grafana/dashboards/realtime-latency.json
web/
└── dev-dashboard/index.html (+ small JS)
replay/manifests/sessions/            (auto-generated per market day)
tests/
├── unit/        bar builder, features, conflation, subscription diffing
├── property/    bars: high ≥ max(open, close), low ≤ min(open, close), volume non-negative
├── integration/ recorded ticks → bars in DB; WS end-to-end
└── fault/       broker disconnect simulation, Redis restart
```

## 8. Deliverables

1. Live ticks → bars → features → Redis → browser pipeline.
2. Historical daily and minute bars backfilled.
3. Push gateway with conflation and resync.
4. API gateway v0 and dev dashboard page.
5. Daily session recordings with manifests.
6. Real-time latency dashboard.

## 9. Acceptance criteria

Code-complete and verified by unit/component tests only — **no Kite Connect account or Docker
infra was available in this build environment**, so nothing here was exercised against a live
broker feed or live infra. See §14 for the full honest breakdown.

- [ ] During market hours, the dev page updates live for the whole v1 universe tier — **not run**.
      `web/dev-dashboard` (login → `/v1/dashboard` → WebSocket subscribe) is written and the
      gateway/push-gateway endpoints it calls are unit-tested, but never opened in a browser
      against a real feed.
- [ ] p95 tick-to-push latency within NFR-1 target — **not measurable**; the tick-to-push latency
      histogram itself isn't wired yet (push gateway's live relay loop is a documented gap, §14).
- [ ] Killing the broker connection shows `degraded/down` status within seconds — `ConnectionManager`'s
      `on_close`/`on_reconnect`/`on_noreconnect` callbacks are implemented and unit-tested
      (`services/tick_ingest/tests/test_connection_manager.py`) but never exercised against a real
      KiteTicker connection.
- [ ] Minute bars in TimescaleDB match broker historical minute bars for a sampled day — **not
      run**; no live Postgres or Kite account to compare against.
- [x] Bar invariants hold (property tests) — `packages/domain/tests/test_bars.py`, Hypothesis.
- [ ] Opening the page for a symbol outside the universe triggers dynamic subscription —
      `SubscriptionManager`'s diffing logic is fully unit-tested
      (`services/tick_ingest/tests/test_subscription_manager.py`), but the live loop that reacts
      to a real `view.subscriptions` event and calls `ConnectionManager.subscribe()` isn't wired
      end-to-end against a real connection.
- [ ] Replaying a recorded session regenerates identical bars and features — the Phase 01 replay
      harness's determinism guarantee (`tests/replay/`) still holds and is unaffected by Phase 02;
      no Phase-02-specific recorded session exists yet to replay (none has been recorded, since
      there's no live feed to record from).
- [ ] At least 5 market sessions recorded — **zero recorded**; no live feed to record.

## 10. Tests

- Unit: bar builder edge cases (session open/close, late ticks, no-trade minutes), features vs
  reference computations on fixed data, conflation behaviour.
- Property: bar invariants; feature windows never use future ticks.
- Integration: recorded ticks through ingest→stream→DB; WebSocket subscribe/resync.
- Fault: disconnect/reconnect, Redis flush → hot state rebuilt from DB.
- Load: synthetic tick generator at 2–5× expected rate for your tier.

## 11. Metrics to record

Tick rate by tier, p95/p99 tick-to-push latency, stream-engine lag at peak (open/close),
backfill durations, discrepancy rate vs broker bars.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Timezone bugs around session boundaries | Store UTC; derive sessions from Clock + calendar; tests at 09:15/15:30 IST |
| Corporate actions distorting features | Keep raw bars; compute features on adjusted series |
| Look-ahead in backfill | Backfilled data gets historical `known_time`, not ingestion time |
| UI flooding | Conflation + per-channel latest-state buffers |
| Token expiry mid-session | Pre-open token check; clear `auth_required` status |

## 13. Items to verify in this phase

V2, V3, V4 (in practice, against live behaviour), V14.

## 14. Outcome log

| Item | Result |
|---|---|
| Universe live-subscribed | **None** — no Kite Connect account available in this build environment. `SubscriptionManager` correctly computes the desired set (universe ∪ watchlist ∪ viewed) in unit tests, but nothing has ever actually subscribed to a live feed. |
| p95 tick-to-push | **Not measured** — no live ticks exist, and the tick-to-push latency histogram isn't wired yet (the push gateway's Redis relay loop is a documented gap; see below). |
| Peak stream lag | **Not measured** — no live Redpanda/consumer load to measure against. |
| Bar discrepancy vs broker | **Not measured** — no live Kite historical API access to compare TimescaleDB bars against. |
| Sessions recorded | **0** (target: ≥5 before Phase 03 starts) — no live feed to record from. **This blocks Phase 03**, which needs recorded sessions for calibration; resolve before starting Phase 03. |
| Date completed | 2026-09-23 — **code-complete only**. Built and passing `make lint`/`make typecheck`/`make test` (301 tests): domain types (`Instrument`, `Bar`, `Universe`) with Hypothesis property tests; `packages/schemas` market/view event payloads and REST API models; `packages/data_access` additions (`BarsRepository`, `InstrumentsRepository`, `WatchlistRepository`); migrations 0006–0010 (instruments, universes, bars/features hypertables, continuous aggregates, corp actions, watchlists); `services/stream_engine` (bar builder, all 5 streaming features, signal detection — fully tested pure logic); `services/tick_ingest` (broker auth, connection manager, normaliser, gap detector, tick archive — broker-facing parts unit-tested against mocks only); `services/scouts/price` (instrument sync, daily/minute backfill with the verified 60-day windowing, corp actions); `services/push` (sessions, conflation, WebSocket protocol, connection handling); `services/gateway` (JWT auth incl. a real `/v1/auth/login`, all four v0 REST endpoints); `web/dev-dashboard` (vanilla-JS page); Grafana `realtime-latency.json`. **Known gaps, explicit rather than silent:** (1) no Kite Connect credentials were available, so every broker-facing code path (`connection_manager.py`, `broker_auth.py`, `instruments.py`, `backfill_daily.py`, `backfill_minute.py`) is unverified against a real account; (2) the push gateway's Redis `live:{symbol}` pub/sub → conflation → WebSocket relay loop isn't wired into `main.py` yet (nothing to relay without a live feed); (3) `handlers.py`'s live feature wiring only computes `log_return`/`realized_vol_30m` end-to-end — `vwap_deviation`, `volume_z_score` and `gap_vs_prev_close` have tested pure functions but aren't wired into the live handler pending their prerequisites (a `VolumeProfile` from backfilled history, prior-close tracking across restarts). Run `make up` against real infra and a real Kite account before treating this phase as functionally complete. |

### 14.1 Follow-up (2026-09-24): free market-data provider

The owner cannot pay for the Kite Connect market-data plan (₹500/month; Zerodha's free Personal API
has no market data), so live ticks and history now go through a provider-neutral seam
(`packages/market_data`, ADR-0012) with **Angel One SmartAPI as the default** and Kite optional.
Angel One adapter: TOTP login, WebSocket 2.0 tick feed (NSE cash, QUOTE mode), instrument master from
the public scrip master, historical candles (30-day minute windows, throttled). Selected via
`MARKET_DATA_PROVIDER` in `tick_ingest` (`feed_factory.py`) and Price Scout (`main.build_client`).
Still **unverified against a live Angel One session**; open questions are listed in
`docs/research/angel-one.md`. Still missing regardless of provider: loading the universe from
`app.universes`, resolving symbols to tokens and subscribing, so a connected feed streams no ticks
until that wiring is added.

## 15. Handoff to Phase 03

Phase 03 needs: backfilled daily/minute history, streaming features, recorded sessions for replay,
the time-of-day volume/volatility profiles, and the stream engine extension points for models.
