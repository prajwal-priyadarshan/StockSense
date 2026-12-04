# Data sources

Nothing is polled until `NEWS_FEEDS` in `.env` names it. A feed is written `name|filings-or-news|https-url`,
several separated by `;`. Whether a publisher allows automated reading is a decision for the person running
StockSense, made feed by feed after reading its terms.

## What was checked on 4 December 2026

Each address was requested once with a plain client that identifies itself and nothing else.

| Feed | Address | Answer | Terms |
|---|---|---|---|
| NSE corporate announcements | `https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml` | 200, 813 items, titled with the company's registered name, dated in IST | **Not read**: the NSE feed page timed out |
| BSE corporate announcements | `https://www.bseindia.com/data/xml/announcements.xml` | 200, a valid feed with no items at that moment | **Not read**: the BSE terms page refused the request (403) |
| BSE notices | `https://www.bseindia.com/data/xml/notices.xml` | 200, 4 items, exchange notices rather than company announcements | As above |
| Economic Times, stocks | `https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms` | 200, 50 items | **Not read**: the research tool refuses to open this publisher's pages |

So no feed has been cleared, and none is enabled. Earlier research is in `research/news-sources.md`; it found NSE's
website hostile to automated access, which is a reason to read NSE's terms before using its feed.

## Turning a feed on

1. Read the publisher's terms for automated access and storage.
2. Add it to `NEWS_FEEDS` in `.env`, for example `NEWS_FEEDS=nse|filings|https://...`.
3. Collect once and look at the result, from `backend/`:

```bash
uv run python -m stocksense_news_scout.main
```

4. Restart the services so the daily run picks the setting up.

## How a feed is treated

- The raw page is stored before it is read. A failing feed is retried after 5 minutes, then twice as long each
  time, up to 6 hours.
- `filings` items are kept only when the title is exactly a company in `backend/universes/company_names.csv`.
  `news` items are kept when they name a ticker or company in it.
- Only a document about exactly one company is read for events. At most `NEWS_EXTRACTION_LIMIT` are read per pass.
- Announcement attachments (PDF) are not downloaded; events come from the feed's own text.
- Only feed text is sent to the configured model, with each reply recorded under `backend/logs/llm/`.

## Quarterly results, deals and institutional money

Nothing is fetched for these. The Fundamental and Flow agents read only files that the person running StockSense
imports, and say "no view" until then.

What a search on 4 December 2026 turned up:

- NSE's [Terms of Use](https://www.nseindia.com/nse-terms-of-use) were reported by the search as forbidding
  systematic or automated collection of the website's data without written consent. **The page itself could not be
  opened** (it timed out), so read it before relying on this. It bears on the NSE announcements feed above too.
- Bulk and block deal data is covered by NSE's [data policy](https://www.nseindia.com/market-data/nse-data-policy).
- No free official interface for quarterly results was found. Libraries that read the NSE website (`nselib`,
  `jugaad-data`) do the automated collection in question. Unofficial Yahoo Finance access describes itself as for
  research and education, and was not adopted: it gives no reliable announcement date.

### Importing

From `backend/`. Add `--check` to see what a file holds without storing it. One bad line rejects the whole file.

```bash
uv run scripts/import_market_data results results.csv
```

```bash
uv run scripts/import_market_data deals --kind bulk bulk.csv --from 2026-11-01 --to 2026-12-04
```

```bash
uv run scripts/import_market_data institutional fiidii.csv
```

**Results** are typed or prepared by you, one line per quarter, amounts in rupees crore:
`symbol,period_end,published,basis,revenue,net_profit,operating_profit,eps,url`. `published` is the day the company
announced the figures; analysis never sees them earlier. `basis` is `consolidated` or `standalone`. The last three
columns may be empty. A quarter is compared only with the same quarter a year earlier, so at least five quarters
back are needed.

**Deals** are the exchange's bulk or block deal download. The columns read are date, symbol, client name, buy/sell,
quantity and trade price; headings are matched loosely. **These headings are from memory and have not been checked
against a real download**, so run `--check` on the first file. State the period you downloaded with `--from` and
`--to`: a day outside every imported period counts as unknown, not as free of deals.

**Institutional figures** are the FII/DII download: category, date and net value in rupees crore.

