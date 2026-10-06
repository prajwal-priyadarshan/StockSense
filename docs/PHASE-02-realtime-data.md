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

Code-complete and verified by unit/component tests only. Real Angel One credentials are present in
this environment (TOTP login and historical candles verified live, per
`docs/research/angel-one.md`), and Docker infra (`make up` / `make migrate` / `make topics`) is
confirmed working as of 2026-10-02 — but nothing here has been exercised against a *live tick
feed* yet, since that update fell on an NSE holiday. See §14 for the full honest breakdown.

- [ ] During market hours, the dev page updates live for the whole v1 universe tier — **not run**.
      `web/dev-dashboard` (login → `/v1/dashboard` → WebSocket subscribe) is written and every
      endpoint it calls — including the push gateway's relay loop (`services/push/relay.py`),
      wired into `main.py` since 2026-10-02 — is unit-tested, but the page has never been opened
      in a browser against a real feed. As of this update (2026-10-02, itself an NSE holiday —
      Gandhi Jayanti), the gap is calendar time against market hours, not missing wiring.
- [ ] p95 tick-to-push latency within NFR-1 target — **instrumented since 2026-10-02, still not
      measured against a real target**. `stocksense_tick_to_push_latency_seconds`
      (`services/push/relay.py`) observes `recv_ts` (stamped at the tick ingestor, carried through
      `stream_engine.handlers` into the `live:` Redis hash) against flush time, unit-tested in
      `services/push/tests/test_relay.py`, and the Grafana panel
      (`infra/grafana/dashboards/realtime-latency.json`) renders p50/p95/p99 via
      `histogram_quantile`. Left unchecked: the histogram now exists and is wired end-to-end, but
      no live session has produced a real p95 number to compare against NFR-1 yet.
- [ ] Killing the broker connection shows `degraded/down` status within seconds — `ConnectionManager`'s
      `on_close`/`on_reconnect`/`on_noreconnect` callbacks are implemented and unit-tested
      (`services/tick_ingest/tests/test_connection_manager.py`) but never exercised against a real
      broker connection (Angel One WebSocket or Kite).
- [ ] Minute bars in TimescaleDB match broker historical minute bars for a sampled day — **not
      run**; no live Postgres or broker account comparison has been done against this build.
- [x] Bar invariants hold (property tests) — `packages/domain/tests/test_bars.py`, Hypothesis.
- [ ] Opening the page for a symbol outside the universe triggers dynamic subscription — **the
      wiring gap is closed, live verification isn't**. `services/tick_ingest/subscription_sync.py`'s
      `SubscriptionSync` (added 2026-10-02) loads `UniversesRepository`/`WatchlistRepository`,
      folds in `view.subscriptions` events, diffs against what's subscribed, resolves symbols to
      instrument tokens via `InstrumentsRepository`, and calls `feed.subscribe()/unsubscribe()` on
      a periodic refresh (`SUBSCRIPTION_REFRESH_SECONDS`) in `main.py` — all unit-tested
      (`services/tick_ingest/tests/test_view_subscriptions.py`). Left unchecked because none of
      this has run against a real feed actually subscribing/unsubscribing live yet.
- [ ] Replaying a recorded session regenerates identical bars and features — the Phase 01 replay
      harness's determinism guarantee (`tests/replay/`) still holds and is unaffected by Phase 02;
      no Phase-02 session has been recorded yet to replay (the recorder is now scheduled, §14, but
      hasn't run against a live trading day yet).
- [ ] At least 5 market sessions recorded — **zero recorded so far**. The recorder itself is now
      built and schedulable (`infra/scripts/record_session`, §14) — what's missing is calendar
      time: every session since this was wired has fallen outside market hours or on a holiday.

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

### 14.2 Follow-up (2026-10-02): remaining wiring gaps closed; still blocked on market hours

Closed every *code* gap left by §14/§14.1 that didn't require a live broker session:

1. **Push relay loop** — `services/push/src/stocksense_push/relay.py` (`QuoteRelay`) now
   subscribes to `live:*`, feeds each session's `ConflationBuffer`, and flushes on
   `PUSH_CONFLATION_MS`; wired into `main.py`'s app lifespan (start/stop alongside the producer).
2. **Live feature wiring** — `stream_engine/handlers.py` now computes all six streaming features
   per finalized bar, not just `log_return`/`realized_vol_30m`: `vwap_deviation`,
   `gap_vs_prev_close` (via a lazily-loaded previous-session close) and `volume_z_score` (via a
   lazily-loaded `VolumeProfile` from backfilled minute bars).
3. **Universe/watchlist subscription wiring** — new `tick_ingest/subscription_sync.py`
   (`SubscriptionSync`) loads `UniversesRepository`/`WatchlistRepository`, resolves symbols to
   instrument tokens, and diffs/applies against the feed on a periodic refresh, folding in
   `view.subscriptions` events from the push gateway.
4. **p95 tick-to-push latency instrumentation** — `recv_ts` (already stamped at the ingestor) now
   carries through `stream_engine.handlers` into the `live:{symbol}` Redis hash and is consumed in
   `QuoteRelay.flush_once` as `stocksense_tick_to_push_latency_seconds`, a histogram the Grafana
   `realtime-latency.json` panel now renders as p50/p95/p99 instead of the "not wired yet"
   placeholder it had. Added `trading_session_window()` to `stocksense_clock.calendar` as a
   byproduct (needed by item 5, reused nowhere else yet).
5. **Session recorder, scheduled** — new `stocksense_replay.session_recorder.record_session`
   records `market.ticks`/`market.bars.1s`/`market.bars.1m`/`market.signals` for a fixed
   wall-clock window (not the idle-timeout `record_topic` from Phase 01, which is wrong for a
   trading session's natural gaps) and writes a manifest via the new `player.dump_manifest`.
   `infra/scripts/record_session` is the daily entry point: it checks `trading_session_window()`
   for today, exits cleanly on a non-trading day or after close, and otherwise records until
   close and writes `replay/manifests/sessions/<date>.yaml`. **Installed as a cron job on this
   machine**: `10 9 * * 1-5` (09:10 IST, weekdays — the script itself no-ops on holidays), logging
   to `logs/record_session.log`. This only actually records sessions if *this* machine is awake
   and online at market open; if the live feed ends up running on a different host (a cloud VM,
   say), move the cron entry there instead.

**Still open, and genuinely can't be closed from this environment right now:**
- No live verification of any of the above — today (2026-10-02) is an NSE holiday (Gandhi
  Jayanti), so there is no live feed to test against regardless of infra. (Docker infra itself
  *did* come up this session, after a `docker ps` 500 from the Desktop socket was fixed by
  restarting Docker Desktop — `make up`/`make migrate`/`make topics` all ran clean against the
  existing `stocksense-{postgres,redis,redpanda}` containers.)
- Zero sessions recorded; the ≥5-sessions gate for Phase 03 is unchanged.
- A cron entry (`10 9 * * 1-5`, logging to `logs/record_session.log`) now runs
  `infra/scripts/record_session` on this machine, but only produces a recording if this machine
  is actually awake and online at market open on a trading day.
- `docs/research/angel-one.md`'s six open questions (price scaling, concurrent-session
  invalidation, minute-lookback depth, reconnect behaviour, static-IP enforcement, ToS permission
  for recording ticks) are all still open — none require code changes, all require a live session.

Tests: 396 passed (up from 390), `make lint`/`make typecheck` both clean.

### 14.3 Follow-up (2026-10-05): infra up, live feed still blocked by broker login

- `make up`, `make migrate` (no pending), `make topics` (no new topics) all ran clean this morning.
- Angel One login from this network **fails at TLS**: `apiconnect.angelone.in` (the SmartAPI REST
  root) and `smartapisocket.angelone.in` (the WebSocket) return `Connection reset by peer` / curl
  exit 35, while DNS resolves and `margincalculator.angelbroking.com` (the public scrip master)
  responds. The login succeeded on 2026-09-24, so this is a network or broker-side change, not a
  credentials problem. Not rerouted to another host: sending the PIN and TOTP elsewhere needs an
  explicit decision.
- Consequently nothing has been run against a live feed, and the 09:10 recorder cron cannot
  capture ticks until login works again.
- Tests: 440 passed (includes the new `packages/quant` suite, which is Phase 03 work).

### 14.4 Status (2026-10-05, evening): REST path verified, live feed still open

Verified today:
- Angel One login works through the configured legacy REST host (`ANGEL_API_ROOT`); §14.3's
  "login fails" note is superseded.
- Historical backfill ran for the `nifty50` universe (50 symbols): 12,550 daily bars (about one
  year) and 451,800 one-minute bars (about 30 days) in TimescaleDB.
- Found and fixed duplicate writes: the bar tables had no unique key, so each backfill run
  re-inserted every bar. Migration `0012_unique_bar_keys.sql` removed identical duplicates and adds
  unique `(symbol, bar_start)` indexes; `BarsRepository.write_bar` now uses `ON CONFLICT DO
  NOTHING`. A second backfill run added zero rows.
- Services start and stop with `make run` / `make stop` / `make status`
  (`infra/scripts/run_services`). All four report ready.
- `make lint`, `make typecheck` and `make test` pass (456 tests).

Still open (none can be closed outside market hours):
- The WebSocket feed connects and is then closed by the server right after the request, with no
  error. This happens on both the official and legacy socket hosts, with every header variant,
  inside and outside the sandbox. Cause unknown; the next check is the first market session
  (2026-10-06, 09:15 IST).
- No live ticks, so the dev page, dynamic subscription, latency p95 and feed-status checks are
  unverified.
- Minute bars are not yet compared against an independent broker source.
- Five market sessions must be recorded before Phase 03 can start. The earliest possible date is
  about 2026-10-12 (sessions on 6, 7, 8 and 9 October, then the next trading day), and only if the
  feed works.

## 15. Handoff to Phase 03

Phase 03 needs: backfilled daily/minute history, streaming features, recorded sessions for replay,
the time-of-day volume/volatility profiles, and the stream engine extension points for models.

## 16. Status update (2026-10-07)

- Fixed: the 09:10 recorder failed on 2026-10-06. SeaweedFS lists no buckets even when one is owned,
  so `ensure_bucket` tried to create it. It now probes with `head_bucket` (commit 54467be).
- Still open, unchanged: no live tick session has been recorded, so the live feed, tick-to-push
  p95, dynamic subscription and broker-bar comparison remain unverified. The 2026-10-06 session
  check could not run after market hours.
- The dev page was not exercised against a live feed. The operations page (`web/dev-dashboard/ops.html`)
  was checked in Chrome against the database.
