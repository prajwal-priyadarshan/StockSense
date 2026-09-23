# Research: Unofficial NSE libraries — V6

Status: **Done** — tested live against NSE on 2026-09-23 in a disposable venv (Python 3.14.7).

- [x] Bulk/block deals
- [x] FII/DII flow data
- [x] F&O ban list
- [x] Index constituents

## Versions and licence

| Library | Version tested | PyPI last release | Licence (PyPI classifier) |
|---|---|---|---|
| `nselib` | 2.5.1 | 2026-05-01 | None declared |
| `jugaad-data` | 0.35.9 | 2026-09-23 (actively maintained) | `YOLO` (non-standard/joke licence string — no real legal terms attached; treat as "use at your own risk", confirm nothing stricter appears in the repo's `LICENSE` file before any commercial use) |

Both are unofficial scrapers of NSE's public JSON/website endpoints, not sanctioned APIs — expect breakage whenever NSE changes its site, and no SLA.

## Findings

### Bulk/block deals — `nselib.capital_market`
- `bulk_deal_data(period="1M")` — **worked**, returned real trade rows (symbol, client, quantity, price) up to 22-Sep-2026.
- `block_deals_data(period="1M")` — **worked**, real rows returned.
- `jugaad-data` has no dedicated bulk/block-deal function; this endpoint is `nselib`-only.

### FII/DII flow data
- `nselib.derivatives.fii_derivatives_statistics(trade_date=...)` — **worked**, but only after installing `xlrd` manually: nselib parses an NSE `.xls` bhavcopy-style report with `pandas.read_excel`, and `xlrd` is **not** declared as a dependency of `nselib` (`pip install nselib` alone leaves this endpoint broken with `NSEdataNotFound: ... Import xlrd failed`). **Action for Phase 01/02: pin `xlrd>=2.0.1` explicitly wherever `nselib` is added as a dependency.**
- `nselib.cash_market` (where FII/DII **cash-market** — as opposed to derivatives — activity would live) is **broken on import** in this release: `from nselib import cash_market` raises `ImportError: cannot import name 'NSEdataNotFound' from 'nselib.libutil'`. This is an internal packaging bug in nselib 2.5.1 (a circular/stale import chain: `cash_market` → `mutual_funds` → `libutil.NSEdataNotFound`, which doesn't exist in `libutil.py`), not an NSE-side or network issue. **FII/DII cash-market activity via `nselib` is currently unusable; do not depend on it without pinning to a fixed working version or patching around the import.**
- Fallback: `nselib.nsdl_fpi.fetch_nsdl_fpi_latest_investment_activity()` **worked** and returns FPI (foreign portfolio investor) net investment by asset class in USD — a usable substitute data source for FII flow if `cash_market` stays broken.
- `jugaad-data` has no FII/DII-specific function.

### F&O ban list — `nselib.derivatives`
- Function is `fno_security_in_ban_period(trade_date=...)`, **not** `fno_ban_list` as named in the phase doc — **worked** once called with the right signature (`trade_date="DD-MM-YYYY"`), returning a plain list of banned symbols (e.g. `['BANDHANBNK', 'INOXWIND', 'LICHSGFIN', 'MANAPPURAM', 'SAIL']`).
- `jugaad-data` has no equivalent.

### Index constituents
- `nselib.capital_market.nifty50_equity_list()` — **worked**, returned the current Nifty 50 constituent table (company name, symbol, etc.). Sibling functions exist for other indices (`niftynext50_equity_list`, `niftymidcap150_equity_list`, `niftysmallcap250_equity_list`, `fno_equity_list`, `fno_index_list`).
- `jugaad-data` does not expose a constituents list; it's oriented around bhavcopy/history/option-chain data instead. Its `NSELive` class does provide live index-level data (`all_indices()`) and market status (`market_status()`), both of which worked without issue, plus `stock_df()` for historical OHLC (worked, returned 13 rows for a 3-week SBIN range) and `holiday_list()` (worked).

## Conclusion for V6

Both libraries are usable, but neither is drop-in reliable:
- **`nselib`** covers the specific endpoints this phase asked about (bulk/block deals, ban list, index constituents) and they work, but (a) `fii_derivatives_statistics` silently depends on `xlrd`, which must be pinned separately, and (b) the entire `cash_market` submodule is currently broken on import due to an internal bug — do not use it as-is for FII/DII **cash** market data; use the `nsdl_fpi` module instead, or pin to a version where `cash_market` imports cleanly.
- **`jugaad-data`** is more actively released (last release the same day as this check) and its live/history/index endpoints all worked cleanly, but it doesn't cover bulk/block deals, ban lists, or constituent lists at all — it's a complement to `nselib`, not a replacement.
- **No architecture change required.** Plan to depend on both libraries for different endpoints (per TRD's existing "nselib / jugaad-data" stack entry), pin exact versions plus `xlrd` in `packages/data_access`, and wrap each unofficial-source call in the adapter-with-graceful-degradation pattern the Phase 00 risk table already calls for, since both are unofficial scrapers with no SLA and can break on any NSE-side change.
