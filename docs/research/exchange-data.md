# Research: Exchange data (NSE/BSE) — V5, V14

Status: **Researched** (open legal question flagged for V5 — see below).

- [x] **V5** — NSE/BSE terms of use for automated access to their public data/sites.
- [x] **V14** — Trading session timings (pre-open, normal, closing) and a reliable holiday calendar source.

## Findings

### V5 — NSE/BSE terms of use for automated access

**NSE.** NSE's published Terms of Use (`https://www.nseindia.com/static/nse-terms-of-use`,
mirrored text confirmed via `https://www.enit.co.in/ORE/termsofuse.htm`, date checked:
2026-09-23) explicitly prohibit automated access:

> "You may not conduct any systematic or automated data collection activities (including
> scraping, data mining, data extraction and data harvesting) on or in relation to our website
> without our express written consent." (§12)

Enforcement clauses back this up: NSE reserves the right to "investigate and take legal action
against anyone who engages in any illegal or prohibited conduct or otherwise violates these Terms
of Use" (§23), and can "cancel access rights immediately without notice, and block access to all
users from that IP address" for suspected credential/access misuse (§20).

**BSE.** BSE's disclaimer page (`https://www.bseindia.com/static/about/disclaimer.htm`) returned
HTTP 403 to an automated fetch during this research pass (itself a small data point — BSE's edge
already blocks some non-browser clients). Secondary sources describe BSE's terms as prohibiting
reproduction, redistribution or retransmission of data obtained from the site, with BSE
disclaiming liability for use of that data; BSE's terms do not appear to contain NSE's explicit
"scraping/data mining/data harvesting" language, but the reproduction/redistribution restriction
and standard copyright notice still cover most automated-extraction use cases in spirit. This
should be treated as **lower-confidence** than the NSE finding — the primary source text could
not be fetched directly and needs a manual re-check (open a private/incognito browser to
`bseindia.com/static/about/disclaimer.htm`) before being relied on for anything beyond personal
use.

**Practical reality vs. the letter of the terms.** Every unofficial NSE/BSE data library
(`nsepy`, `nsetools`, `jugaad-data`, `bsedata`, `bsescraper`, etc. — see
`docs/research/nse-libraries.md`) works by scraping these same public endpoints and is used
widely in the open-source community; GitHub issue threads on `nsepy` and `nsetools`
("Legality of the API", "Legality aspects") show this exact question has been raised repeatedly
by users with no definitive resolution. **This is a genuine grey area, not a cleared risk:**

- NSE's terms of use are unambiguous that automated collection is prohibited without written
  consent, and NSE has demonstrated it can and does block access at the IP level.
- In practice, personal/non-commercial, low-frequency, rate-limited scraping for a single
  individual's research tool is what essentially every open-source NSE library does, and no
  known enforcement action has been publicly reported against an individual retail user for it.
- This is **not legal advice** and should not be read as clearance. The safe, defensible position
  for StockSense is: (a) prefer the officially licensed Kite Connect API (broker relationship,
  see `docs/research/broker.md`) for anything price/order related, (b) treat NSE/BSE
  website-scraping-derived data (bulk/block deals, FII/DII flows, F&O ban list, corporate
  announcements not otherwise available via Kite) as a "use at your own risk, personal-use only,
  rate-limited, gracefully-degrading" data source, never a hard dependency, and (c) do not
  redistribute or commercialize anything derived from NSE/BSE site data. This aligns with the
  Phase 00 risk mitigation ("unofficial NSE libraries fail → adapters degrade gracefully").
- Revisit before Phase 07/08 (live trading) alongside the SEBI regulatory research
  (`docs/research/regulation.md`) — the personal-research-tool posture changes if StockSense is
  ever used for anything beyond the account holder's own trading.

Source: NSE Terms of Use (`nseindia.com/static/nse-terms-of-use`, §12/§20/§23, confirmed via
mirror `enit.co.in/ORE/termsofuse.htm`), BSE disclaimer (`bseindia.com/static/about/disclaimer.htm`,
fetch blocked — needs manual re-check), `github.com/swapniljariwala/nsepy` issue #46 ("Legality
of the API"), `github.com/vsjha18/nsetools` issue #23 ("Legality aspects"). Date checked:
2026-09-23.

### V14 — Trading session timings and holiday calendar

**Session timings (NSE equities, IST), date checked 2026-09-23:**

| Session | Timing | Notes |
|---|---|---|
| Pre-open | 09:00–09:15 | Order entry 09:00–09:08 (randomized close between 09:08–09:10); order matching/price discovery 09:10–09:12; buffer 09:12–09:15 |
| Normal (continuous) | 09:15–15:30 | Regular continuous order matching, Monday–Friday |
| Closing session | 15:30–15:40 | Closing price = weighted average of trades 15:00–15:30 |
| Post-closing | 15:40–16:00 | Orders at the closing price only |

Source: aggregated from Zerodha's own support documentation
(`support.zerodha.com/category/trading-and-markets/trading-faqs/market-sessions/articles/what-are-the-market-timings`)
and corroborating secondary sources (indmoney.com, iiflcapital, onetrader.in market-timing
explainers), cross-checked against each other for consistency. Zerodha's own support doc is the
most authoritative of these since Kite Connect is StockSense's broker of record — worth a final
cross-check against NSE's own circulars once building the trading-calendar/session logic in
Phase 02, since NSE occasionally runs special sessions (e.g. Muhurat trading, disaster-recovery
drills) with non-standard timings announced by circular.

**Holiday calendar source.** NSE publishes the authoritative equities trading holiday list at
`https://www.nseindia.com/resources/exchange-communication-holidays`. This page requires a
browser session (returned a timeout to a direct automated fetch in this research pass, and NSE's
own terms — see V5 above — prohibit automated scraping of it); it is not a stable machine-readable
API. Confirmed for 2026: 08-Nov-2026 (Diwali Laxmi Pujan) is a trading holiday with Muhurat
Trading held on that day per NSE circular (timing announced separately). Different segments
(equities, equity F&O, commodities, currency derivatives) have **different holiday calendars** —
currency derivatives includes extra holidays (e.g. Chhatrapati Shivaji Maharaj Jayanti, Gudi
Padwa, Annual Bank Closing, Id-E-Milad) not observed by the equity segment.

**Recommendation for Phase 02 implementation:** don't scrape the NSE holidays page at runtime.
Instead: (a) at setup/deploy time, manually transcribe the current year's equity-segment holiday
list from the NSE circular/page into a versioned config file (`packages/config`), one row per
holiday with date + description + segment; (b) treat Kite Connect's own market-hours/holiday
awareness (if exposed via its API — cross-check in `docs/research/broker.md`) as a secondary
cross-check at runtime; (c) add a yearly manual-review task (e.g. a December reminder) to refresh
next year's holiday list, since NSE typically publishes the following year's calendar in
December. Zerodha's own annually-published holiday page
(`zerodha.com/marketintel/holiday-calendar/`) is a convenient secondary source for cross-checking
the transcription each year, though NSE's own circular remains the primary source.

Date checked: 2026-09-23.
