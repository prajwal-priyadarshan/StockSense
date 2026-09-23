# ADR 0010: Data sources for news/filings/flows

Status: accepted
Date: 2026-09-22 (accepted 2026-09-23)

Context: Phase 05's evidence extraction and Phase 04's belief layer need concrete, licensed
sources for news, corporate filings, and market flow data (FII/DII, bulk/block deals).

Decision: For v1:
- **News / general evidence**: Economic Times Markets RSS feed — free, official syndication feed,
  low ToS risk (`docs/research/news-sources.md`).
- **Corporate announcements / filings**: BSE Corporate Announcements RSS feed, covering
  SEBI-LODR disclosures for dual-listed names — free, official, low ToS risk. Direct scraping of
  `nseindia.com`'s announcement pages is explicitly rejected (its Terms of Use prohibit automated
  access without written consent, and the site enforces this with aggressive anti-bot measures —
  `docs/research/exchange-data.md` V5, `docs/research/news-sources.md` candidate 3).
- **Bulk/block deals, F&O ban list, index constituents**: `nselib` (`capital_market` and
  `derivatives` submodules) — confirmed working live against these exact endpoints
  (`docs/research/nse-libraries.md`).
- **FII/DII flow**: `nselib.derivatives.fii_derivatives_statistics` for derivatives flow (requires
  pinning `xlrd>=2.0.1`, an undeclared dependency). `nselib.cash_market` is currently broken on
  import (packaging bug in 2.5.1) — use `nselib.nsdl_fpi` as the FPI-flow substitute until
  `cash_market` is fixed upstream or pinned to a working release.
- `jugaad-data` is kept as a secondary source for live index/market-status/history data
  (`all_indices`, `market_status`, `stock_df`, `holiday_list`), which it covers cleanly, but it has
  no bulk/block-deal, ban-list, or constituents endpoints — it complements `nselib`, not replaces
  it.

Alternatives considered:
- Direct NSE website scraping for announcements — rejected: NSE's Terms of Use explicitly
  prohibit automated data harvesting without written consent and the site technically resists
  naive automated access; BSE's RSS feed covers the same disclosure obligations for dual-listed
  names with materially lower ToS risk.
- `nselib.cash_market` for FII/DII cash-market flow — rejected for now: broken on import in the
  current release; revisit once a fixed version ships or patch around the bug if this data becomes
  a blocking dependency before then.

Consequences: Evidence-ledger source adapters (Phase 04/05) are built against: BSE RSS + ET
Markets RSS for news/filings, `nselib` for deals/ban-list/constituents/derivatives-flow (with
`xlrd` pinned), `nselib.nsdl_fpi` for FPI flow, and `jugaad-data` for live index/history data. Both
unofficial libraries are wrapped in the adapter-with-graceful-degradation pattern (Phase 00 risk
table) since neither has an SLA and both can break on an NSE-side change. Re-confirm the BSE RSS
feed URLs resolve from the actual server environment before Phase 05 depends on them (the feed
directory page returned HTTP 403 to an automated fetch during research, though the underlying feed
URLs were not directly tested).

Verification notes: See `docs/research/news-sources.md` (V7) and `docs/research/nse-libraries.md`
(V6), both verified 2026-09-23.
