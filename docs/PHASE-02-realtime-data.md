# Phase 02 — Real-Time Data

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | Phase 01 (both parts) |
| Unlocks       | Phase 03 |
| Release       | R0 — Plumbing |
| Status        | **Current.** Code-complete for the single-tenant path; the live tick feed is unverified; Part B (tenant-aware feed and the frontend shell) is not started |
| Demo at end   | During market hours, a browser page shows live NSE prices for the watchlist union, minute bars accumulate in TimescaleDB, and two tenants with different watchlists each see only their own symbols from one shared feed |

---

## 1. Goal

Get real market data flowing end to end: broker authentication and token lifecycle, the instrument
master, historical backfill, live tick ingestion, bar and feature building, a push path to the
browser, the first REST endpoints, and a minimal frontend shell. New in v2: the subscription set is
the **union of all tenants' needs**, and the push path is tenant-aware.

## 2. Why this phase exists

Everything downstream consumes bars and features. Until data actually flows, no model, belief or
alert can be validated against reality, and the latency budget that the whole three-speeds design
rests on is unmeasured.

This phase is also where the shared-core economics are first realised: one subscription per symbol
serves every tenant watching it. Getting that right here means per-tenant cost never includes feed
cost.

## 3. Prerequisites

- [x] Phase 01 Part A acceptance criteria met.
- [ ] Phase 01 Part B acceptance criteria met *(tenancy foundation — required before §6B)*.
- [x] V2, V3, V4, V14 answered (feed limits, token lifecycle, feed granularity, session times).
- [x] ADR-0009 (universe tier) accepted.
- [x] ADR-0012 (market-data provider abstraction) accepted.
- [x] Broker application created; credentials stored as secrets.
- [ ] ADR-0017 (frontend stack) accepted *(required before §6B.4)*.

## 4. Scope

### Part A — the data path (code-complete, feed unverified)

Broker authentication and token health; instrument master sync; historical daily and minute
backfill; tick ingestion with normalisation, gap detection and reconnection; the stream engine
(bars, the five streaming features, signal detection); TimescaleDB hypertables and continuous
aggregates; the push gateway with conflation; API gateway v0 with authentication and the first
endpoints; a development dashboard; the session recorder.

### Part B — tenant-aware feed and frontend shell (not started)

Watchlists driving the subscription union; dynamic subscribe and unsubscribe as tenants add and
drop symbols; per-tenant push subscriptions and connection caps; symbol-count quota enforcement;
broker-disconnect propagation to subscriptions; the `frontend` frontend shell with login,
registration and a prices-only dashboard.

**Out of scope:** models, beliefs, evidence, agents, alerts, trading.

## 5. Architecture slice

[`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md) §4.5 (real-time path), §4.2 (edge layer), §5.1 and §5.2
(flows), §9 (tenancy), and [`TRD.md`](TRD.md) §5.6–§5.8.

## 6. Step-by-step instructions — Part A

### 6.1 Broker authentication and token lifecycle

1. Provider-neutral credential handling in `packages/market_data` behind the ADR-0012 interface.
2. A scheduled token health check before market open; on failure, publish
   `status:feed = auth_required` and alert, rather than failing silently at 09:15.
3. Store tokens encrypted. In v2, a tenant's own credentials use the per-tenant envelope path from
   Phase 01; the platform's data-feed credential, if the provider model is one application
   credential for market data, is a platform secret.

### 6.2 Instrument master

Daily sync of tradable instruments into `market.instruments`: token, symbol, exchange, lot size,
tick size, expiry where applicable. Resolve symbol changes and delistings rather than leaving
orphans, because a stale instrument token silently stops a subscription.

### 6.3 Price Scout — historical backfill

Daily bars for the universe, then minute bars within the provider's lookback window. Respect
per-request lookback caps (V4) by windowing requests. Idempotent: a second run inserts zero rows,
which migration `0012` and `ON CONFLICT DO NOTHING` now guarantee.

### 6.4 Tick ingestor

1. Maintain the broker WebSocket connection with heartbeat monitoring.
2. Normalise ticks into `market.ticks` with both exchange and receive timestamps.
3. Detect gaps; on reconnect, backfill the missing minutes from the REST historical API.
4. Publish feed status to Redis `status:feed` as `connected`, `degraded`, `down` or `auth_required`.
5. Respect the instrument-per-connection limit (V2); open additional connections as the union grows.

### 6.5 Stream engine

Build 1 s and 1 min bars closed by event time via the `Clock`, with a grace window for late ticks.
Compute the five streaming features (log return, realized volatility, VWAP deviation, volume
z-score against a time-of-day profile, gap versus previous close). Emit signals on threshold
crossings. Restore per-symbol windows from TimescaleDB on start.

### 6.6 TimescaleDB

Hypertables for `bars_1s` (short retention), `bars_1m` and `bars_1d`; continuous aggregates for
5 m, 15 m and 1 h; compression after a configured interval; unique `(symbol, bar_start)` keys.

### 6.7 Push gateway

WebSocket sessions, subscription tracking, conflation to the latest state per symbol per interval,
backpressure by dropping intermediate states, heartbeats, and resume with `last_seq`.

### 6.8 API gateway v0

Authentication, `/v1/dashboard`, `/v1/stocks/{symbol}`, `/v1/watchlist`, `/v1/system/status`.

### 6.9 Development dashboard

A dependency-free page showing live prices and connection status. It is kept permanently as a feed
debugging tool, separate from the product frontend.

### 6.10 Session recorder

A scheduled job recording each market session to a replay dataset. Phase 03 cannot start without
at least five recorded sessions.

### 6.11 Observability

Tick-to-push latency histogram, consumer lag, feed status timeline, conflation drops, bars built per
minute.

## 6B. Step-by-step instructions — Part B (tenant-aware feed and frontend)

### 6B.1 Watchlists drive the subscription union

1. `app.watchlists` and `app.watchlist_items` are class T with RLS (created in Phase 01).
2. A write publishes `watchlist.changed` carrying `tenant_id` and the symbol delta.
3. The tick ingestor maintains an in-memory **reference count per symbol**: the number of active
   tenants watching it, plus a flag for membership of the universe tier. It subscribes when a
   symbol's count goes from zero to one and unsubscribes when it returns to zero.
4. The reference count is rebuilt from the database on start, not accumulated from events alone,
   because an event replay after a restart would otherwise double-count.
5. The universe tier is a floor: tier symbols stay subscribed regardless of tenant interest, so the
   shared analytical core keeps working with no tenants online.

This is the step that makes feed cost independent of tenant count, and it is worth stating as an
invariant to test: **the number of broker subscriptions equals the number of distinct symbols
wanted, never the number of (tenant, symbol) pairs.**

### 6B.2 Dynamic subscription for viewed symbols

When a tenant opens a symbol outside their watchlist and the universe tier, the gateway publishes a
short-lived view subscription. The ingestor subscribes, and the subscription expires on a timer
unless renewed by continued viewing. This keeps the "look at anything" experience without
permanently growing the union.

### 6B.3 Tenant-aware push

1. On WebSocket connect, verify the token and register the connection under its tenant; enforce the
   per-tenant connection cap and reject beyond it with a typed close code.
2. A client may subscribe to shared channels (`live:{symbol}`, later `belief:*`, `screener:*`) only
   for symbols the tenant is entitled to see, and to the implicit `alerts` and `orders` channels,
   which resolve from the token and never from a client-supplied tenant ID.
3. Fan-out reads each shared Redis channel once per push process and distributes in memory to every
   subscribed connection. Subscribing to Redis once per tenant would multiply Redis traffic by the
   tenant count for no benefit.
4. Enforce the symbol-count quota on watchlist writes, with the typed quota error.

### 6B.4 Frontend shell (ADR-0017)

Create `frontend` per [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §7 and
[`UI-SPEC.md`](UI-SPEC.md) §14: Vite, router, API client with token refresh, types generated from
the OpenAPI schema, `tokens.css`, `AppShell` with the top bar (workspace, market status, feed
status), Login, Register, and a Dashboard showing symbol, last, change and age — with `—`
placeholders where beliefs will later appear, and every state from
[`UI-SPEC.md`](UI-SPEC.md) §8 handled from the start.

### 6B.5 Broker disconnect propagation

Disconnecting a broker must, within one minute: stop that tenant's contribution to the subscription
union, drop symbols whose reference count falls to zero, and stop portfolio sync when it exists
(Phase 06). PRD AC0.5 requires this and it is easy to forget, because the credential deletion path
and the subscription path are in different services.

## 7. File structure added in this phase

See [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §3 and §7. Part A added `services/tick_ingest`,
`services/stream_engine`, `services/push`, `services/gateway`, `services/scouts/price`,
`packages/market_data`, migrations 0005–0012, `tools/dev-dashboard` and the Grafana latency
dashboard. Part B adds `frontend`, subscription-reference-count modules in `tick_ingest`, the
tenant registry in `push`, and a `view_subscriptions` migration (next free number; `0028` is no longer the next one).

## 8. Deliverables

1. Verified broker authentication with a pre-open token health check.
2. Instrument master sync and idempotent historical backfill.
3. Live tick ingestion with gap detection and reconnection.
4. Stream engine producing bars, features and signals.
5. TimescaleDB hypertables and continuous aggregates.
6. Push and API gateways with authentication.
7. The development dashboard and the product frontend shell.
8. The session recorder, with at least five sessions recorded.
9. Tenant-aware subscriptions with a proven union invariant.

## 9. Acceptance criteria

Status as of 2026-10-06. The feed has never delivered a live tick, so most criteria remain open.

### Part A

- [x] Bar invariants hold under property tests — `packages/domain/tests/test_bars.py`, Hypothesis.
- [x] Historical backfill is idempotent — a second run over the Nifty 50 universe added zero rows after migration `0012`.
- [x] Infrastructure, migrations and topics apply cleanly, and all four services start and report ready.
- [x] Broker REST authentication and historical candles work against a real account.
- [ ] During market hours, the development page updates live for the whole universe tier — **not achieved.** The WebSocket connects and the server closes it immediately; the first live-session attempt (2026-10-06, 09:16 IST) failed with "max retry attempts reached".
- [ ] p95 tick-to-push latency within the NFR-1 target **[TARGET]** — instrumented since 2026-10-02, **never measured** for want of ticks.
- [ ] Killing the broker connection shows `degraded` or `down` within seconds — the connection manager's logic is unit-tested against mocks only.
- [ ] Minute bars in TimescaleDB match the broker's historical minute bars for a sampled day — **not done.**
- [ ] Opening a symbol outside the universe triggers a dynamic subscription — **not done.**
- [ ] Replaying a recorded session regenerates identical bars and features — blocked on having a recording.
- [ ] At least five market sessions recorded — **zero recorded.** The recorder is scheduled, but its most recent run failed when the object-store bucket check returned 404 (2026-10-06, uninvestigated).

### Part B

- [ ] Two tenants with overlapping watchlists produce exactly one broker subscription per distinct symbol (the union invariant).
- [ ] Removing a symbol from the last interested tenant's watchlist unsubscribes it within the configured interval.
- [ ] Restarting the ingestor rebuilds the reference count from the database and produces the same subscription set.
- [ ] A tenant cannot subscribe over WebSocket to a symbol they are not entitled to, nor to another tenant's `alerts` or `orders` channel.
- [ ] Exceeding the symbol quota returns the typed quota error naming the limit.
- [ ] Disconnecting a broker stops that tenant's feed contribution within one minute and is audited.
- [ ] The frontend shell renders the dashboard, handles every state in [`UI-SPEC.md`](UI-SPEC.md) §8, and is usable at 375 px width.
- [ ] One Redis subscription per shared channel per push process, regardless of tenant count (asserted by a test).

## 10. Tests

Part A: unit tests for normalisation, the bar builder, gap detection, feature maths and the
windowing of backfill requests; property tests for bar invariants; integration tests for
tick-to-Redis-to-WebSocket; a replay determinism test once a recording exists.

Part B: a union-invariant test with three tenants and overlapping watchlists; a reference-count
rebuild test across a restart; a WebSocket authorisation test attempting cross-tenant channel
subscription; a quota test; a disconnect-propagation test; a load test with many connections across
many tenants measuring fan-out cost.

## 11. Metrics to record

Tick-to-push p95 and p99; ticks per second at peak; bars built per minute; consumer lag; feed uptime
during market hours; reconnection count and duration; distinct symbols subscribed versus
(tenant, symbol) pairs — the ratio is the shared-core efficiency measure.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|--------------------------------------------------|---------------------------------------------------------------------------|
| Token expiry mid-session | Pre-open health check; `auth_required` status; alert |
| Silent feed death | Heartbeat monitoring and a staleness flag, not just connection state |
| Subscribing per (tenant, symbol) | Reference counting with the union invariant under test |
| Reference count drifting after a restart | Rebuild from the database, never from event replay alone |
| Instrument-per-connection limit hit as tenants grow | Multiple connections; monitor headroom against V2 |
| Late ticks corrupting closed bars | Grace window, then amend; never silently discard |
| Unbounded WebSocket queues for slow clients | Conflation and dropping intermediate states |
| Redis fan-out multiplied by tenant count | One subscription per shared channel per process |
| Dynamic view subscriptions never expiring | Timer-based expiry with renewal on continued viewing |
| Treating "it works outside market hours" as working | Nothing is verified until it has run during a live session |

## 13. Items to verify in this phase

V2 (instrument and connection limits, re-checked as the union grows), V3 (token lifecycle), V4
(lookback caps), V14 (session times and holidays). Also, unresolved and currently blocking: the
cause of the broker WebSocket closing immediately after connect, and the session recorder's
object-store 404.

## 14. Outcome log

| Item | Result |
|---|---|
| Universe live-subscribed | **None** — no Kite Connect account available in this build environment. `SubscriptionManager` correctly computes the desired set (universe ∪ watchlist ∪ viewed) in unit tests, but nothing has ever actually subscribed to a live feed. |
| p95 tick-to-push | **Not measured** — no live ticks exist, and the tick-to-push latency histogram isn't wired yet (the push gateway's Redis relay loop is a documented gap; see below). |
| Peak stream lag | **Not measured** — no live Redpanda/consumer load to measure against. |
| Bar discrepancy vs broker | **Not measured** — no live Kite historical API access to compare TimescaleDB bars against. |
| Sessions recorded | **0** (target: ≥5 before Phase 03 starts) — no live feed to record from. **This blocks Phase 03**, which needs recorded sessions for calibration; resolve before starting Phase 03. |
| Date completed | 2026-09-23 — **code-complete only**. Built and passing `make lint`/`make typecheck`/`make test` (301 tests): domain types (`Instrument`, `Bar`, `Universe`) with Hypothesis property tests; `packages/schemas` market/view event payloads and REST API models; `packages/data_access` additions (`BarsRepository`, `InstrumentsRepository`, `WatchlistRepository`); migrations 0006–0010 (instruments, universes, bars/features hypertables, continuous aggregates, corp actions, watchlists); `services/stream_engine` (bar builder, all 5 streaming features, signal detection — fully tested pure logic); `services/tick_ingest` (broker auth, connection manager, normaliser, gap detector, tick archive — broker-facing parts unit-tested against mocks only); `services/scouts/price` (instrument sync, daily/minute backfill with the verified 60-day windowing, corp actions); `services/push` (sessions, conflation, WebSocket protocol, connection handling); `services/gateway` (JWT auth incl. a real `/v1/auth/login`, all four v0 REST endpoints); `tools/dev-dashboard` (vanilla-JS page); Grafana `realtime-latency.json`. **Known gaps, explicit rather than silent:** (1) no Kite Connect credentials were available, so every broker-facing code path (`connection_manager.py`, `broker_auth.py`, `instruments.py`, `backfill_daily.py`, `backfill_minute.py`) is unverified against a real account; (2) the push gateway's Redis `live:{symbol}` pub/sub → conflation → WebSocket relay loop isn't wired into `main.py` yet (nothing to relay without a live feed); (3) `handlers.py`'s live feature wiring only computes `log_return`/`realized_vol_30m` end-to-end — `vwap_deviation`, `volume_z_score` and `gap_vs_prev_close` have tested pure functions but aren't wired into the live handler pending their prerequisites (a `VolumeProfile` from backfilled history, prior-close tracking across restarts). Run `make up` against real infra and a real Kite account before treating this phase as functionally complete. |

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
   `backend/scripts/record_session` is the daily entry point: it checks `trading_session_window()`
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
  `backend/scripts/record_session` on this machine, but only produces a recording if this machine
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
  (`backend/scripts/run_services`). All four report ready.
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

### 14.5 Status (2026-10-06): feed repaired, object store swapped, minute bars checked

- **Feed:** `.env` endpoints fixed to `*.angelone.in`; the SDK close-handler crash fixed in
  `feed.py` (regression test added); `status:feed` written every 5 s by the ingestor
  (`feed_status.py`); the gateway reports `down` when the hash is more than 15 s stale (verified
  live by hard-killing the ingestor). Live ticks confirmed at 14:13 IST (151 ticks in 25 s).
- **Object store:** MinIO's upstream image is not pullable anonymously, and the `minio` service
  was behind a disabled profile. Replaced by SeaweedFS (S3 API on host port 8333), now started by
  `make up`. Round-trip through `ObjectStoreClient` verified. `S3_ENDPOINT_URL` moved to 8333.
- **Minute bars vs Angel One candles, 2026-10-05, five symbols:** 1,800 of 1,805 returned bars
  match exactly on OHLC and volume. Two discrepancies remain, both in the closing window:
  (1) the broker returns no candles for 15:15-15:28 (except 15:11-15:14), while the DB has
  15:20-15:28 and lacks 15:15-15:19; (2) the 15:29 candle has the same price but volume 633k in the
  DB and 0 from the broker. Not resolved: only a second independent source could say which is
  right. The acceptance item stays open.
- Still open and gated on live sessions: the dev page in a browser, dynamic subscription, p95
  latency, degraded/down on a real disconnect, and five recorded sessions (earliest about
  2026-10-12).

### 14.x Follow-up (2026-11-17): first live session

The live Angel One feed worked for a full session with the owner's own credentials. What was
measured, replacing the "not measured" rows above:

| Item | Result |
|---|---|
| Universe live-subscribed | 50 symbols (Nifty 50), about 689,000 ticks ingested on 2026-11-17 |
| p95 tick-to-push | 283 quotes sampled at the push gateway: all under 0.5 s, about 93 percent under 0.25 s (ingestor receipt to WebSocket flush; the broker-to-ingestor leg is not included). Target is 1 s |
| Bar discrepancy vs broker | 55 one-minute bars across 5 symbols: close differs by a median of 0.75 bps (p95 2.70, max 11.88); our high never above and low never below the broker's on any bar; volume ratio 1.0 |
| Sessions recorded | 1 (2026-11-17), the second (2026-11-18) is in progress; target is 5 |
| Feed resilience | The feed dropped about a dozen times when the machine's network went down (about 11:54 to 13:02 IST) and reconnected by itself |

Four causes of "never received a tick" were found and fixed: the settings did not find the repo-root
`.env` when run from `backend/`; the Redis container had a corrupt port binding; `market.bars_1s`
had no unique index, so every live bar write failed (migration 0026); and nothing restarted the feed
after the SDK gave up reconnecting (`ResilientFeed`). The live path had never been run for real, so
none of these showed in unit tests.

## 15. Handoff to Phase 03

Phase 03 needs: backfilled daily/minute history, streaming features, recorded sessions for replay,
the time-of-day volume/volatility profiles, and the stream engine extension points for models.

## 16. Status update (2026-10-07)

- Fixed: the 09:10 recorder failed on 2026-10-06. SeaweedFS lists no buckets even when one is owned,
  so `ensure_bucket` tried to create it. It now probes with `head_bucket` (commit 54467be).
- Still open, unchanged: no live tick session has been recorded, so the live feed, tick-to-push
  p95, dynamic subscription and broker-bar comparison remain unverified. The 2026-10-06 session
  check could not run after market hours.
- The dev page was not exercised against a live feed. The operations page (`tools/dev-dashboard/ops.html`)
  was checked in Chrome against the database.
