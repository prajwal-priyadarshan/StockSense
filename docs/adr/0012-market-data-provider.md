# ADR 0012: Market-data provider abstraction; Angel One as the free default

Status: accepted
Date: 2026-09-24

Context: Phase 02 was built against Kite Connect only (`KiteTicker`, `KiteConnect.historical_data`).
Zerodha's free "Personal" Kite Connect plan excludes all market data, live and historical, and live
ticks need the paid ₹500/month plan (`docs/research/broker.md` V1). The project owner cannot commit
to that subscription, so a free source of live ticks and history is needed for Phases 02–03
(Phase 03 needs ≥5 recorded live sessions). This revises the "Kite is the tick source" assumption
in ADR-0009 and `ARCHITECTURE.md` §4.5.

Decision: Introduce a provider-neutral seam in a new `packages/market_data` package — two small
protocols, `TickFeed` (live ticks) and `MarketDataClient` (instrument master + historical candles) —
and add an **Angel One SmartAPI** implementation as the default (`MARKET_DATA_PROVIDER=angelone`).
Kite stays as an optional paid provider (`MARKET_DATA_PROVIDER=kite`).

The protocols are deliberately shaped like what Kite already exposes (`ConnectionManager`,
`KiteConnect.instruments`/`historical_data`), so the existing Kite code satisfies them unchanged and
the Angel adapter maps *to* Kite's canonical dict shapes. Normaliser, handlers, backfill and tests
were left as they were; only type annotations and provider selection changed. `tick_ingest` picks
its feed in `feed_factory.build_feed`; Price Scout picks its client and minute-candle window in
`main.build_client` (Angel: 30 days per request, Kite: 60).

Alternatives considered:
- **Fyers API v3** — also free, higher limits (5,000 symbols/connection). Not chosen first only
  because Angel One's free historical-data and TOTP-based programmatic login are better documented;
  the seam makes adding it a matter of one more adapter.
- **Upstox** — free, but the basic tier's per-connection limit is lower and mode-dependent.
- **Dhan** — data APIs are free only with 25 trades in 30 days, otherwise ₹499/month: no saving
  over Kite.
- **Kite MCP / Kite free Personal API** — neither provides streaming ticks or history, so they
  remain useful for portfolio reads (Phase 07/08) but cannot feed Phase 02.
- **Rewrite `tick_ingest`/Price Scout around a new neutral tick type** — cleaner in theory, but
  would have invalidated ~40 passing tests for no functional gain; the canonical-dict approach
  costs one documented convention.

Consequences:
- Free live data needs an Angel One account plus `ANGEL_API_KEY`, `ANGEL_CLIENT_CODE`, `ANGEL_PIN`,
  `ANGEL_TOTP_SECRET`. Login is programmatic (TOTP derived from the injected `Clock`), so there is
  no daily browser step, unlike Kite. The TOTP secret and PIN are sensitive; they live only in the
  untracked `.env` as `SecretStr`.
- v1 scope stays NSE cash equities (`-EQ` series): instrument tokens are only unique per segment,
  and `market.instruments` is keyed by token alone, so other segments are dropped rather than risk
  token collisions.
- Angel limits (`docs/research/angel-one.md`): 1,000 instruments per WebSocket connection, 3
  connections, ~3 historical requests/second, 30 days per 1-minute candle request. The Nifty 50
  universe (ADR-0009) uses ~5% of one connection.
- Everything Angel-specific is **unverified against a live session** (no account available when
  written). Field names and the public scrip master were checked against the official SDK source
  and the real file; login, streaming and candle responses have not been run.
- A provider-independent gap remains: nothing yet loads the universe from `app.universes`, resolves
  symbols to instrument tokens, and calls `subscribe`, so a connected feed streams no ticks until
  that wiring lands.

Verification notes: `docs/research/angel-one.md` (checked 2026-09-24).
