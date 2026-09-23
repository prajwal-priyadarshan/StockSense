# Research: News sources — V7

Status: **Researched** (initial pass; revisit before Phase 05 build).

Shortlist 2–3 news/filings sources with acceptable terms and a programmatic access path
(API, RSS, or permitted scraping).

- [x] Candidate 1 — BSE Corporate Announcements RSS — official, free, low ToS risk
- [x] Candidate 2 — Economic Times Markets RSS — public syndication feed, personal-use friendly
- [x] Candidate 3 — NSE corporate announcements — official site actively blocks automated access; not viable as a direct source for v1

## Findings

### Candidate 1 — BSE Corporate Announcements RSS

- **What it provides**: Corporate announcements, notices and Sensex-related updates published by
  BSE as they go out on bseindia.com — the same disclosures NSE publishes for dual-listed
  companies, since disclosure obligations under SEBI LODR apply to both exchanges.
- **Access method**: Public RSS feed, listed on BSE's own RSS feed directory
  (`beta.bseindia.com/rss-feed.html`), with separate feeds per category (Sensex, Notices, Corp
  Announcements). No authentication or API key required — subscribe by URL.
- **Terms**: This is a feed BSE itself publishes for syndication/reading, not a scraped page, so
  it carries materially lower ToS risk than scraping bseindia.com's HTML. No published rate limit;
  poll at a reasonable interval (e.g. every few minutes) rather than continuously.
- **Cost**: Free.
- **Caveat**: My own fetch of `beta.bseindia.com/rss-feed.html` during this research returned
  HTTP 403 (likely a bot-detection/user-agent block on the directory page itself, not necessarily
  on the underlying feed URLs) — confirm the actual feed URL resolves before depending on it, and
  have a fallback (e.g. a third-party RSS relay, or the unofficial `BseIndiaApi` Python package)
  if BSE's own endpoint proves unreliable for server-side polling.
- Source: [BSE RSS Feed directory](https://beta.bseindia.com/rss-feed.html) (fetch blocked with
  403, date checked: 2026-09-23); corroborated via search snippet describing available categories.
- Date checked: 2026-09-23.

### Candidate 2 — Economic Times Markets RSS

- **What it provides**: General market news, stock-specific coverage, IPOs, and sector news via
  the Economic Times' published RSS feeds (e.g. its Markets/Stocks feed), which explicitly exists
  for syndication to RSS readers.
- **Access method**: Public RSS feed URL, no auth. Feed directories (Feedspot, Feeder) list the
  specific per-section URLs under `economictimes.indiatimes.com`.
- **Terms**: Publishing an RSS feed is an explicit invitation to automated consumption for reading
  purposes; general web-scraping legal guidance (and industry practice) treats internal
  research/alerting use of a publisher's own RSS feed as materially lower-risk than scraping full
  article pages or reselling content. Avoid republishing full article text; treat the feed as a
  pointer/evidence source (headline, snippet, link, timestamp), consistent with how StockSense
  uses news as evidence rather than as display content.
- **Cost**: Free.
- Source: [The Economic Times RSS feed listing](https://rss.app/rss-feed/the-economic-times-rss-feed),
  [Top 100 Economic Times RSS Feeds — Feedspot](https://rss.feedspot.com/the_economic_times_rss_feeds/).
  Date checked: 2026-09-23.

### Candidate 3 (rejected for direct use) — NSE corporate announcements

- **What it provides**: The primary/official disclosure source (`nseindia.com`), including
  corporate announcements, board meeting outcomes, and results — generally the most complete and
  authoritative filings source for NSE-listed names.
- **Access attempted**: Direct fetch of `nseindia.com`'s terms-and-conditions page during this
  research timed out (60s), consistent with widely reported anti-bot behaviour on nseindia.com —
  it requires a browser-like session (cookies/headers from an initial page load) before API-style
  endpoints respond, and aggressively rate-limits or blocks naive automated requests.
- **Terms**: Not confirmed directly (page fetch failed); general community consensus (see V6
  research on `nselib`/`jugaad-data`) is that NSE tolerates moderate, session-emulating automated
  access from unofficial libraries in practice but does not offer a public terms-of-use carve-out
  for it, and imposes technical friction rather than a clear licence.
- **Decision**: Do not build a direct NSE scraper for v1. Cover NSE-sourced filings/flows through
  the unofficial libraries evaluated separately (`docs/research/nse-libraries.md`, V6), which
  already handle the session/anti-bot mechanics, and treat BSE RSS as the lower-risk fallback for
  the same underlying disclosures on dual-listed names.
- Date checked: 2026-09-23 (fetch attempt).

## Recommendation for v1

Use **BSE Corporate Announcements RSS** (filings/disclosures) + **Economic Times Markets RSS**
(general news/evidence) as the two v1 news sources, both free and lower ToS risk than scraping.
Do not build a direct scraper against `nseindia.com`; rely on the unofficial NSE libraries (V6)
for anything BSE's feed doesn't cover. Revisit before Phase 05 (evidence extraction) build to
confirm the BSE feed URLs are reachable from the server environment StockSense will run in, since
the directory page itself returned 403 during this pass.
