# Research: Regulation — V8 (initial pass; revisited in Phase 07/08)

Status: **Initial pass done** (2026-09-23). This is a preliminary read for Phase 00 planning
purposes only. It is **not legal advice** and must be re-verified against the primary SEBI
circular text and Zerodha's current developer console before Phase 07 (paper trading) and again
before Phase 08 (live trading), since the framework's implementation deadline (April 1, 2026)
falls inside this project's likely build window.

- [x] Current SEBI retail algorithmic trading framework: algo IDs, static IP requirement,
      order-rate thresholds, registration requirements.
- [x] Zerodha's own notices/policies for algo trading via Kite Connect.
- [x] What applies specifically to a personal-use, non-distributed system.

## Findings

### The governing circular

SEBI's framework for "Safer participation of retail investors in Algorithmic trading" was issued
2025-02-04 (circular SEBI/HO/MIRSD/MIRSD-PoD/P/2025/0000013) and its implementation timeline was
extended by SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/132 (2025-09-30). The glide path found in secondary
sources: brokers began registering retail algo products with exchanges from October 2025; from
2026-01-05 non-compliant brokers were barred from onboarding new retail API clients; and
**2026-04-01** is when the full framework becomes mandatory for all stockbrokers.
[VERIFY before relying further] — I did not manage to load the full primary-source circular text
(SEBI's page returned only metadata to the fetch tool); the dates above come from secondary
summaries (see sources) and should be cross-checked against the circular PDFs directly.

Source: [SEBI — Extension of timeline circular, 2025-09-30](https://www.sebi.gov.in/legal/circulars/sep-2025/extension-of-timeline-for-implementation-of-sebi-circular-dated-february-04-2025-on-safer-participation-of-retail-investors-in-algorithmic-trading-_96979.html) (date checked: 2026-09-23)

### Static IP whitelisting

Brokers must "not permit open APIs and allow access only through a unique vendor client specific
API key and static IP whitelisted by the broker to ensure identification and traceability of the
algo provider and the end user." For Zerodha/Kite Connect concretely: you register a static IP
under "IP Whitelist" on your `developers.kite.trade` profile. Only **order-placement endpoints**
are validated against the whitelisted IP — market data (WebSocket ticks), order book, positions,
etc. remain reachable from any IP. Multiple Zerodha trading accounts can share one developer
profile/static IP (useful for a single personal deployment).

Source: [Zerodha Kite Connect developer forum — Preparing to comply with SEBI's retail algo rules](https://kite.trade/forum/discussion/15912/preparing-to-comply-with-sebis-retail-algo-rules-static-ip-ratelimits-order-types) (date checked: 2026-09-23)

**Design implication:** the OMS/broker-adapter service (Phase 08) that actually places orders
needs a stable egress IP (e.g. a fixed-IP NAT gateway, VPS, or a paid static-IP proxy service) —
this cannot be a dev laptop on a home connection with a rotating IP. This is a real infra
requirement to plan for before Phase 08, not just a Kite account setting.

### Order-rate threshold and exchange registration

A strict **10 orders-per-second** rate limit applies per client ID (account-specific, regardless
of how many apps/IPs are involved). Exceeding it returns an HTTP 429. **To place more than 10
orders/sec, the strategy must be registered with the exchange** as a algo/strategy and receive a
strategy/Algo ID that must be tagged on every order sent to the exchange; orders without it risk
being flagged or rejected once the framework is fully in force.

**For this project specifically:** StockSense's OMS (Phase 07 TRD §13) is designed around
human-approved individual trade proposals, not high-frequency order bursts — it should stay
comfortably under 10 orders/sec by construction, which means **exchange strategy registration is
likely not required for v1's use pattern**, but this must be re-confirmed once the OMS's actual
order-submission pattern (including any batching/slicing logic) is implemented in Phase 07, and
again before Phase 08 go-live, since the fully-mandatory date (2026-04-01) may have passed by
then and enforcement specifics could differ from what's summarized here.

Source: same Kite Connect forum thread as above (date checked: 2026-09-23).

### Other Kite Connect API changes bundled with this compliance push

- Market and SL-M orders now require a non-zero `market_protection` parameter; orders with
  `market_protection=0` are rejected. (`market_protection=-1` applies the broker's default
  protection band.) This affects the OMS broker adapter's order-construction code in Phase 08.
- MCX does not support IOC orders in the algo segment (not relevant to StockSense's equity/index
  scope unless that changes).

### What applies to a personal-use, non-distributed system

Nothing found so far suggests a carve-out for "personal use" as distinct from any other retail
API user — the static-IP-whitelisting and rate-limit rules appear to apply to every Kite Connect
API client placing orders, regardless of whether the algo is used only by its owner or offered to
others. The main practical differentiators for a personal-use system are (a) staying under the 10
orders/sec threshold avoids the exchange-registration/Algo-ID burden, and (b) there's no
requirement found (yet) to register as a Research Analyst / Investment Adviser purely for
generating one's own trade signals for one's own account — but this specific point needs a
proper legal read, not a web-search-based one, before Phase 08.

## Revisit before Phase 07/08

- [ ] Read the primary SEBI circular text directly (PDF), not just secondary summaries — the
  2026-04-01 mandatory date and the glide-path dates above are sourced from blogs/aggregators and
  a forum post, not the circular itself.
- [ ] Confirm current Kite Connect API docs / developer console UI still match the static-IP and
  rate-limit behaviour described here (broker-side implementation details can change).
- [ ] Get a definitive answer on whether running an automated system that only trades the
  operator's own account (never advises or trades for others) has any SEBI registration
  obligation beyond the broker-level API/algo rules (Research Analyst / Investment Adviser
  regulations are a distinct regime from the algo-trading circular and were not researched here).
- [ ] Decide and document (as an ADR before Phase 08) how the OMS will guarantee it stays under
  the 10 orders/sec threshold (e.g. a hard rate limiter in the broker adapter) so exchange
  strategy registration can be avoided, or plan for registration if it can't be avoided.
- [ ] Verify the static-IP hosting approach for the Phase 08 deployment (fixed-IP VPS/NAT vs a
  paid static-IP proxy) against Kite Connect's current whitelisting mechanics.
