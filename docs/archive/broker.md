# Research: Broker (Kite Connect) — V1–V4

Status: **Done** — verified against Kite Connect official docs, Zerodha support articles, and
the Kite Connect developer forum (Zerodha-run, but not the formal API reference — flagged per
item below).

- [x] **V1** — Subscription cost and what it includes (REST API, historical data, WebSocket streaming).
- [x] **V2** — KiteTicker WebSocket: instrument limits per connection, connections per API key, subscription modes (LTP/quote/full) and which fields each provides.
- [x] Access token lifetime and the re-login/refresh flow.
- [x] **V4** — Historical data granularity and lookback limits for minute bars.
- [x] Order API rate limits (orders/sec, orders/day).

## Findings

### V1 — Subscription cost and what it includes

Kite Connect is a single paid API subscription at **₹500/month per API key** (as of Feb 2025 the
separate ₹2,000/month "historical data" add-on was folded in and the base fee was lowered from
₹2,000 → ₹500). The ₹500/month subscription now includes, with no further paid tiers:
- Full REST API (orders, positions, holdings, margins, instruments, quotes).
- Historical candle data API (previously a separate ₹2,000/month add-on — now free with the base
  subscription).
- KiteTicker WebSocket streaming (was always included in the base subscription, never a separate
  charge).

Source: [Zerodha: Historical data & live market data payment plan](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/historical-data-and-live-market-data-payment-plan) · [Kite Connect forum: Historical data is now free](https://kite.trade/forum/discussion/14806/historical-data-is-now-free-with-base-kite-connect-subscription) · [Kite Connect forum: Revising fees ₹2000→₹500](https://kite.trade/forum/discussion/15015/revising-kite-connect-fees-from-2000-to-500-per-month) · [Zerodha API product page](https://zerodha.com/products/api/). Date checked: 2026-09-23.

Open question: the current ₹500/month figure and forum threads are consistent across multiple
sources checked today, but Zerodha has changed this pricing twice in recent years (₹2000 →
partial → ₹500), so re-confirm the price on the official pricing page immediately before
committing to a paid subscription, rather than trusting this document indefinitely.

### V2 — KiteTicker WebSocket instrument limits, connections, modes

- **Per connection**: up to **3,000 instruments** may be subscribed on a single WebSocket
  connection. Subscribing beyond this returns an error for the excess instruments; the existing
  connection and its already-subscribed instruments keep streaming.
- **Per API key**: up to **3 WebSocket connections** are allowed concurrently, so the practical
  ceiling per API key is on the order of **9,000 instrument-subscriptions** (3 × 3,000), though
  this is additive across separate sockets, not a single-socket limit.
- **Subscription modes** (per Kite Connect v3 WebSocket docs): `ltp` (last traded price only,
  smallest payload), `quote` (LTP + OHLC + volume + best 5 bid/ask depth is **not** included —
  depth requires `full`), and `full` (quote fields + full market depth + OI for F&O). Exact
  per-mode field lists are in the official docs page below and should be read directly when
  implementing the ingestion adapter (Phase 02), since Kite has revised the binary packet format
  across versions.

Source: [Kite Connect v3 WebSocket streaming docs](https://kite.trade/docs/connect/v3/websocket/) · [Kite Connect forum: 3000 instrument limit error](https://kite.trade/forum/discussion/5271/error-cant-subscribe-to-more-than-3000-instruments) · [Kite Connect forum: WebSocket connections per app](https://kite.trade/forum/discussion/11179/how-many-websocket-connection-per-kite-connect-app). Date checked: 2026-09-23.

**Unblocks ADR-0009**: Nifty 50 is ~50 instruments (well under 3,000/connection), so a T2 (Nifty
50) universe uses under 2% of a single connection's instrument budget. **Nifty 500 (T3) is also
comfortably within a single connection's 3,000-instrument limit** — the constraint that mattered
in the ADR's "may be viable with no architecture change" clause does not bind at either tier;
500 instruments fits in one WebSocket connection with room to spare. The real constraints on
tier choice are therefore not the broker's instrument limit but TimescaleDB write volume and LLM
evidence-extraction cost at T3 scale — both cited as reasons in ADR-0009 and unaffected by this
finding. **Answer: yes, comfortably** — Nifty 50 uses ~1.7% of the per-connection limit; even
Nifty 500 uses ~17%.

### V3 — Access token lifetime and re-login flow

Access tokens are valid for the remainder of the trading day and are **force-expired daily
between roughly 06:45 AM and 07:30 AM IST** (not a fixed exact second — Zerodha flushes tokens in
that window). SEBI/exchange rules require a manual login at least once per day, so there is no
way to obtain a long-lived or refresh token — the standard flow is: complete the login redirect
(generates a `request_token`), exchange it for an `access_token` via the API secret, and repeat
this once every day before market open. This has a direct architecture implication: any
automated/live-trading path (Phase 08) needs either a scheduled human-in-the-loop login step each
morning, or a documented (and TOS-compliant) automation of the login form — to be resolved in
Phase 08, not now.

Source: [Kite Connect forum: exact access token expiry time](https://kite.trade/forum/discussion/7610/when-exactly-does-the-access-token-expire-for-the-day) · [Kite Connect forum: access token validity](https://kite.trade/forum/discussion/7759/access-token-validity). Date checked: 2026-09-23.

### V4 — Historical data granularity and lookback limits

Per-interval maximum lookback per single API request (official Kite Connect historical data
docs):

| Candle interval | Max lookback per request |
|---|---|
| minute | 60 days |
| 3 / 5 / 10 minute | 100 days |
| 15 / 30 minute | 200 days |
| 60 minute | 400 days |
| day | 2000 days |

To backfill further history at 1-minute granularity, the client must loop across successive
60-day windows and stitch results together — this is a real implementation constraint for the
replay/backfill pipeline (Phase 01/03), not just a documentation note.

Source: [Kite Connect v3 historical candle data docs](https://kite.trade/docs/connect/v3/historical/) · [Kite Connect forum: historical data limit discussion](https://kite.trade/forum/discussion/15111/historical-data-limit-60-days). Date checked: 2026-09-23.

### Order API rate limits

- Order placement: **10 requests/second**.
- Orders across all segments/varieties: **400 orders/minute**.
- Daily cap: **5,000 orders per user/API key per day** (risk-management ceiling).
- Order modification: **max 25 modifications per order**, then it must be cancelled and
  re-placed.
- Other endpoint rate limits: quote endpoint 1 req/sec, historical candle endpoint 3 req/sec, all
  other endpoints 10 req/sec.

Source: [Kite Connect v3 exceptions/rate-limits docs](https://kite.trade/docs/connect/v3/exceptions/). Date checked: 2026-09-23.

These limits matter directly for Phase 07 (Risk Warden/OMS): the OMS's own internal rate-limiting
and backoff must stay under these ceilings, and the 5,000 orders/day cap is a hard sizing input
for any strategy that trades frequently across the full universe.
