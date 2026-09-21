# StockSense-AI — News-to-Baskets Enhancement Plan

A build plan for the next major capability: **crawl financial news across the whole
market, resolve which stocks each story is about, judge how long that story's effect
lasts, and sort the resulting stocks into investable baskets (short-term, swing,
medium-term, long-term, avoid)** — plus a set of signature features (§12) that make
this more than another news-sentiment dashboard.

This document is written against the code as it stands today. Every "modify" path
below is a real file; every "create" path is new.

> **Not investment advice.** Everything this system produces is a research artifact.
> See [Compliance & disclaimers](#14-compliance--disclaimers) before showing baskets
> to anyone but yourself.̆

---

## Contents

| § | Section |
|---|---|
| 1 | [Where the project actually is today](#1-where-the-project-actually-is-today) |
| 2 | [Target architecture](#2-target-architecture) |
| 3 | [Phase 0 — Foundations](#3-phase-0--foundations-do-this-first) |
| 4 | [Phase 1 — Market-wide news ingestion](#4-phase-1--market-wide-news-ingestion) |
| 5 | [Phase 2 — Entity linking](#5-phase-2--entity-linking-news--ticker) |
| 6 | [Phase 3 — News enrichment / catalyst model](#6-phase-3--news-enrichment-the-catalyst-model) |
| 7 | [Phase 4 — The basket engine](#7-phase-4--the-basket-engine) |
| 8 | [Phase 5 — API surface](#8-phase-5--api-surface) |
| 9 | [Phase 6 — Frontend](#9-phase-6--frontend) |
| 10 | [Phase 7 — Scheduling](#10-phase-7--scheduling) |
| 11 | [Phase 8 — Performance & backtesting](#11-phase-8--performance-tracking--backtesting) |
| **12** | **[Signature features — the novelty layer](#12-signature-features--the-novelty-layer)** |
| 13 | [Phase 10 — Hardening](#13-phase-10--hardening) |
| 14 | [Compliance & disclaimers](#14-compliance--disclaimers) |
| 15 | [Testing](#15-testing) |
| 16 | [Milestones](#16-milestones) |
| 17 | [File-change summary](#17-file-change-summary) |
| 18 | [Open decisions](#18-open-decisions) |

---

## 1. Where the project actually is today

### 1.1 What works

| Area | File | Status |
|---|---|---|
| Price history + technicals | `backend/data/price_fetcher.py`, `backend/signals/technical.py` | RSI, MACD histogram, Bollinger position, volume ratio |
| Fundamentals | `backend/data/fundamentals_fetcher.py` | PE, EPS, revenue growth, 52w range |
| Per-ticker news pull | `backend/data/news_fetcher.py` | Finnhub primary → Yahoo RSS fallback, `trafilatura` body extraction |
| Reddit sentiment | `backend/data/sentiment_fetcher.py` | VADER over subreddit search |
| Signal assembly | `backend/signals/aggregator.py` | `build_signal_context(ticker)` → one flat dict |
| LLM scoring | `backend/agent/{prompt_builder,scorer,parser}.py` | Groq call, regex-parsed `===SCORES_START===` block, heuristic fallback |
| Persistence | `backend/models.py` | `Stock`, `DailyScore` (1d/1w/1m), `SignalSnapshot`, `NewsArticle` |
| Orchestration | `backend/pipeline/{runner,scheduler,seed}.py` | Nightly APScheduler 20:30 IST; Vercel Cron via `GET /pipeline/run` |
| API | `backend/routers/*.py` | stocks, scores, recommendations, news, pipeline, demo |
| Frontend | `frontend/src/pages/*.jsx` | Home, Dashboard, Prediction, StockDetail, SignIn |

### 1.2 The gaps this plan closes

These are the specific reasons the current code cannot do "scrape news → baskets":

1. **News is pull-by-ticker, never crawl-the-market.** `fetch_news(ticker)` is only
   ever called from `build_signal_context()`. The system can answer "what's the news on
   RELIANCE.NS?" but never "which stocks are in the news today?" — which is exactly the
   direction discovery needs to run.
2. **`NewsArticle` is a dead table.** `grep -rn NewsArticle backend/` shows it is only
   *read* (`routers/news.py`) and never written. `GET /api/v1/news/` returns `[]`
   forever. There is no dedup, no history, no corpus to mine.
3. **No entity linking.** Nothing maps the string "Tata Consultancy" or "TCS" in an
   article body to `TCS.NS`. Without this, a market-wide crawl produces text nobody can
   act on.
4. **No event understanding.** An earnings beat and a Twitter rumour are both just "a
   headline" to `prompt_builder.py`. Basket routing lives or dies on knowing that a
   fraud probe echoes for quarters while an analyst upgrade fades in days.
5. **No basket concept anywhere.** `DailyScore` has `score_1d/1w/1m`, which is a good
   horizon *substrate*, but `GET /recommendations/top-picks` just sorts everything by
   `score_1m` and slices. There is no grouping, no conviction, no weight, no membership
   history.
6. **Universe is a hardcoded 12 NSE names.** `config.STOCK_UNIVERSE` and
   `pipeline/seed.py` mirror `frontend/src/data/tickers.js`. News-driven discovery will
   surface tickers outside this list constantly.
7. **`alembic` is in `requirements.txt` but there is no `alembic/` directory.** Schema
   changes today rely on `Base.metadata.create_all()` in `main.py`, which creates new
   tables but **never alters existing ones**. This plan adds columns to existing tables;
   without migrations, deploys will silently run on a stale schema.
8. **SQLite default is ephemeral on Render/Vercel.** A news corpus that resets on every
   deploy is worthless for novelty detection, narrative tracking, and backtesting.

---

## 2. Target architecture

```
                         ┌─────────────────────────────────────┐
                         │  SOURCE REGISTRY (news_sources.py)  │
                         │  RSS feeds · sitemaps · APIs        │
                         └──────────────┬──────────────────────┘
                                        │
   ┌────────────────────────────────────▼─────────────────────────────────────┐
   │ STAGE 1 — INGEST          pipeline/news_ingest.py                        │
   │ fetch feeds → normalise → dedup (URL + SimHash) → extract body           │
   │ → persist NewsArticle                                                    │
   └────────────────────────────────────┬─────────────────────────────────────┘
                                        │
   ┌────────────────────────────────────▼─────────────────────────────────────┐
   │ STAGE 2 — LINK            nlp/entity_linker.py                           │
   │ alias registry + fuzzy match + LLM disambiguation                        │
   │ → NewsMention(article, stock, confidence, is_primary)                    │
   └────────────────────────────────────┬─────────────────────────────────────┘
                                        │
   ┌────────────────────────────────────▼─────────────────────────────────────┐
   │ STAGE 3 — ENRICH          agent/news_analyst.py                          │
   │ event_type · direction · magnitude · durability_days · novelty           │
   │ → NewsAnalysis        ──┬── narrative clustering (§12.1)                 │
   └─────────────────────────┼──────────┬─────────────────────────────────────┘
                             │          │
   ┌─────────────────────────▼──────────▼─────────────────────────────────────┐
   │ STAGE 4 — SCORE           signals/aggregator.py (extended) + agent/scorer │
   │ technicals + fundamentals + CATALYST FEATURES → DailyScore               │
   └────────────────────────────────────┬─────────────────────────────────────┘
                                        │
   ┌────────────────────────────────────▼─────────────────────────────────────┐
   │ STAGE 5 — ROUTE           baskets/classifier.py + baskets/builder.py     │
   │ gates → horizon fit → conviction → weights → BasketSnapshot/Holding      │
   │                         ──┬── bear-case pass (§12.5)                     │
   └───────────────────────────┼────────┬─────────────────────────────────────┘
                               │        │
   ┌───────────────────────────▼────────▼─────────────────────────────────────┐
   │ STAGE 6 — SERVE           routers/baskets.py · routers/news.py           │
   │ Frontend: /baskets · /news · StockDetail "Catalysts" tab                 │
   └──────────────────────────────────────────────────────────────────────────┘
                                        │
   ┌────────────────────────────────────▼─────────────────────────────────────┐
   │ STAGE 7 — LEARN           baskets/performance.py + calibration (§12.4)   │
   │ realised returns → updated durability priors → back into STAGE 3         │
   └──────────────────────────────────────────────────────────────────────────┘
```

Design rules to hold to:

- **Each stage is independently runnable and idempotent.** Re-running ingest must not
  duplicate articles; re-running a basket build for a date must replace, not append.
- **Stages communicate through the database, not in-memory dicts.** This is the break
  from today's `build_signal_context()` monolith, and it is what makes the crawler
  schedulable on a different cadence from the scorer.
- **Every LLM call is optional.** `agent/scorer.py` already degrades to
  `_heuristic_score()` when `GROQ_API_KEY` is missing. Every new LLM stage must have the
  same deterministic fallback, or the project stops being runnable by a stranger who
  clones it.

---

## 3. Phase 0 — Foundations (do this first)

Nothing below works reliably without these three.

### 3.1 Introduce Alembic

```bash
cd backend
alembic init alembic
```

- Point `alembic/env.py` at `database.Base.metadata` and `config.settings.DATABASE_URL`.
- Generate a baseline matching the current schema; stamp existing DBs with it.
- Keep `Base.metadata.create_all()` in `main.py` for the local SQLite path, but make
  production run `alembic upgrade head` on boot (add to `backend/Dockerfile` CMD or
  `render.yaml` `preDeployCommand`).

**Why now:** Phases 1–5 add a dozen tables and several columns to existing ones.

### 3.2 Make Postgres the real default

- `DATABASE_URL` already exists in `config.py` and `psycopg2-binary` is already a
  dependency. Document a Supabase Postgres connection string in `backend/.env.example`.
- Add a `postgres:16` service to `docker-compose.yml` so local dev matches prod.
- The news corpus needs full-text search and vector similarity later; Postgres gives
  `tsvector` free and `pgvector` cheaply (§12.1).

### 3.3 New dependencies

Append to `backend/requirements.txt`:

```
rapidfuzz          # fast alias matching for entity linking
simhash            # near-duplicate article detection
httpx              # async concurrent feed fetching
tenacity           # retry/backoff for flaky feeds
python-dateutil    # tolerant published-date parsing
scikit-learn       # TF-IDF + clustering for narrative threads (§12.1)
networkx           # peer-graph propagation (§12.6)
```

Optional, gated behind a config flag because it is a heavy download:

```
transformers       # FinBERT financial sentiment (ProsusAI/finbert)
torch              # ~2GB; only if FINBERT_ENABLED=true
```

> Default to VADER + LLM. FinBERT should be opt-in so the Docker image stays small and
> Render's free tier still builds.

Optional, gated the same way, for the NSE-specific free data sources in §4.7:

```
jugaad-data        # NSE/BSE bhavcopy + historical data, no API key — only if NSE_LIBS_ENABLED=true
```

> These scrape NSE's own site under the hood and break when NSE reshapes its frontend.
> Never let a failure here interrupt the core pipeline — same deterministic-fallback
> principle as everything else in this list.

---

## 4. Phase 1 — Market-wide news ingestion

### 4.1 Source registry — `backend/data/news_sources.py` (new)

A declarative list, not code scattered across fetchers:

```python
@dataclass(frozen=True)
class NewsSource:
    key: str              # "moneycontrol_markets"
    name: str             # "Moneycontrol"
    kind: str             # "rss" | "api" | "sitemap" | "screener"
    url: str
    tier: int             # 1 = wire/exchange, 2 = major outlet, 3 = aggregator/blog
    region: str           # "IN" | "US" | "GLOBAL"
    fetch_body: bool      # run trafilatura on the article page?
    poll_minutes: int     # per-source cadence
```

Starting set (India-first, matching the seeded NSE universe):

| Key | Source | Tier | Notes |
|---|---|---|---|
| `nse_announcements` | NSE corporate announcements | 1 | Primary source — highest trust |
| `bse_announcements` | BSE corporate filings | 1 | Primary source |
| `moneycontrol_markets` | Moneycontrol markets RSS | 2 | Broad NSE/BSE coverage |
| `et_markets` | Economic Times Markets RSS | 2 | High volume |
| `livemint_markets` | Mint Markets RSS | 2 | Good corporate-action coverage |
| `business_standard_markets` | Business Standard RSS | 2 | |
| `thehindu_business` | The Hindu BusinessLine RSS | 2 | |
| `finnhub_general` | Finnhub `/news?category=general` | 2 | Already have the key + client |
| `yahoo_headline` | Existing per-ticker RSS | 3 | Keep as the ticker-targeted fallback |
| `nse_top_movers` | NSE most-active / top gainers-losers / 52w-high-low | 1 | `kind: "screener"` — see §4.8, not an article feed |
| `moneycontrol_top_gainers` | Moneycontrol gainers/losers/most-active pages | 2 | `kind: "screener"` |
| `screener_in_screens` | Screener.in public screens (e.g. Coffee Can, Piotroski) | 3 | `kind: "screener"`; throttle hard, see §4.8 |
| `trendlyne_analyst_ratings` | Trendlyne upgrade/downgrade lists | 3 | `kind: "screener"` |

**Do this before adding any source:** check `robots.txt` and terms of service, and
prefer the publisher's own RSS/API over scraping article HTML. See §13.1.

### 4.2 Crawler — `backend/data/news_crawler.py` (new)

- `fetch_source(source) -> list[RawArticle]` — feedparser for RSS, `httpx` for APIs.
- Concurrency with `httpx.AsyncClient` + a semaphore (cap ~5 in flight).
- `tenacity` retry with exponential backoff; a dead source logs and is skipped, never
  raises into the pipeline.
- Conditional GET: persist `ETag` / `Last-Modified` per source in a new `SourceState`
  table so repeat polls are cheap.
- Per-source rate limiting (`poll_minutes` respected, plus a politeness delay).

### 4.3 Body extraction — `backend/data/extractor.py` (new)

Lift and generalise the existing `_article_text()` from `news_fetcher.py`:

- `trafilatura` first, BeautifulSoup `<p>` join as fallback (already the working logic).
- Add: paywall detection (short body + known paywall markers → keep summary only),
  boilerplate stripping, language detection, `max_chars` truncation before it ever
  reaches an LLM prompt.
- `news_fetcher.py` should import from here rather than keeping its private copy.

### 4.4 Deduplication

Two layers, both needed — syndicated wire copy is the single biggest source of noise:

1. **Exact:** `NewsArticle.url` is already `unique=True`. Normalise first — strip
   `utm_*`, `?ref=`, trailing slashes, AMP suffixes.
2. **Near-duplicate:** SimHash of the normalised title + first 500 chars of body. Store
   as `content_hash`; on collision within a 48h window, attach the new source to the
   existing article as a `NewsArticleSource` row (raising its corroboration count)
   instead of inserting a second article.

Corroboration count matters downstream: three tier-2 outlets carrying the same story is
a stronger signal than one, and it is the cheapest credibility proxy available.

### 4.5 Schema changes — `backend/models.py`

Extend `NewsArticle`:

```python
content_hash   = Column(String(64), index=True)      # SimHash, near-dup detection
source_key     = Column(String(64), index=True)      # → NewsSource registry
source_tier    = Column(Integer, default=3)
published_at   = Column(DateTime(timezone=True), index=True)  # PROPER datetime
language       = Column(String(8), default="en")
processed_at   = Column(DateTime(timezone=True), nullable=True, index=True)
corroboration  = Column(Integer, default=1)
```

> **Migration note:** `published_at` is currently `String(64)`. Add a new
> `published_at_dt` column, backfill with `dateutil.parser`, then swap. Do not in-place
> alter a column other code reads.

New: `SourceState` (etag / last-modified / last-polled per source) and
`NewsArticleSource` (the corroboration join).

### 4.6 Ingest job — `backend/pipeline/news_ingest.py` (new)

```python
def ingest_news(source_keys: list[str] | None = None, since_hours: int = 24) -> IngestReport
```

Returns counts of fetched / new / duplicate / failed per source. Log the report — this
is the operational health check for the whole feature.

### 4.7 Free market-data & news API catalogue (research pass — Sept 2026)

Free-tier limits move often — re-check each provider's own docs at signup time before
hardcoding a rate limit into `market_data_providers.py`. What follows is the current
shape of the landscape and where each one fits this project.

**General market data (price/fundamentals) — candidates to sit behind `price_fetcher.py`
and `fundamentals_fetcher.py` as fallbacks when yfinance rate-limits:**

| Provider | Free tier (approx., verify at signup) | Coverage | Fit for this project |
|---|---|---|---|
| **Finnhub** *(already integrated)* | 60 calls/min | Company news, quotes, fundamentals; mostly US/global large-cap | Keep as primary — the most generous free cadence of the group |
| **Twelve Data** | ~800 requests/day, ~8/min | 50+ exchanges incl. NSE (`XNSE`) and BSE, quotes + technicals, WebSocket on higher tiers | Best free fallback for NSE-listed price data specifically — confirm the ticker you need resolves under `XNSE`/`XBOM` before relying on it |
| **Alpha Vantage** | ~25 requests/day | Global equities/FX/crypto, 50+ pre-built technical indicators | Too thin a budget to poll a universe with; useful only as an occasional technicals cross-check on a handful of names |
| **Financial Modeling Prep (FMP)** | Free tier, several hundred req/day, endpoint-gated | Fundamentals, statements, ratios — US-heavy | Secondary fundamentals cross-check for US tickers only; thin NSE coverage |
| **Tiingo** | ~1,000 req/day | US equities EOD + news | Skip while the universe stays NSE-first; revisit if §18's US-universe decision goes yes |
| **Marketstack** | ~100 req/month | Global EOD | Too small to build a dependency on; mention only as a last resort |

**News & sentiment — candidates alongside the RSS registry in §4.1:**

| Provider | Free tier (approx.) | What it adds |
|---|---|---|
| **Marketaux** | Free key, limited daily requests, delayed/limited article bodies | Ships **entity-tagged sentiment for 5,000+ tickers already resolved** — genuinely useful as a second opinion for §5's entity linker on the names it covers, and as tier-3 corroboration |
| **NewsData.io** | Free tier available (daily request cap) | General/business news backup alongside the RSS registry |
| **Finnhub** *(already integrated)* | Shares the 60 calls/min budget above | Company news endpoint already wired into `news_fetcher.py` |

**NSE/BSE-specific, free, no API key (Indian-market-first — use these before reaching
for a paid provider):**

| Tool | What it gives |
|---|---|
| `jugaad-data` (PyPI) | Historical/live NSE + RBI data straight from NSE's own site; actively maintained, has a CLI |
| `nsepython` (PyPI) | NSE India functions migrated from the unmaintained NSEpY/NSETools |
| `nselib` (PyPI) | Bhavcopy, India VIX, index and F&O derivative stats |
| NSE/BSE official bhavcopy CSV | Free, no key, official EOD data — the right source for §11.2's point-in-time backtests |

These unofficial NSE libraries scrape NSE's own site under the hood and periodically
break when NSE changes its frontend — treat them as optional and gated exactly like
FinBERT (§3.3): a config flag, a deterministic skip on failure, never a hard dependency.

**Recommendation for this project:** keep Finnhub + yfinance as primary (as today), add
Twelve Data as the NSE-aware price/technicals fallback, add `jugaad-data` as the
bhavcopy/backtest source of record, and prototype Marketaux as a second entity-linking
signal before spending any budget on a paid tier. None of §12's signature features
require a paid API to be worth building.

### 4.8 Stock-pick discovery scraping — from lists to candidate tickers

§4.1's crawl produces articles to *read*. This is a second, cheaper source type that
produces tickers to *notice* — it directly closes gap 1.2.6 (the hardcoded 12-name
universe) without waiting for an article to mention a name nobody seeded yet.

**Sources** (the `kind: "screener"` rows in §4.1's table; check `robots.txt` and ToS
before enabling each one, per §13.1 — NSE's own pages are the highest-trust, lowest-risk
option since they're the primary source anyway):

- NSE's own "Most Active Securities", "Top Gainers/Losers", "52-Week High/Low" pages —
  official, free, same trust tier as `nse_announcements`.
- Moneycontrol "Top Gainers/Losers", "52-Week High/Low", "Most Active" pages.
- Screener.in public screens (e.g. "Coffee Can", "Piotroski") — throttle hard (1 req/2s
  minimum, per §13.1) and prefer their CSV export where one exists over scraping the
  rendered page.
- Trendlyne analyst-rating pages (upgrades/downgrades) — tier 3, corroborate before
  acting on a single listing.

**Parser** — `backend/data/discovery_scraper.py` (new). These are structured HTML
tables, not prose, so `pandas.read_html` (already a dependency) or a targeted
BeautifulSoup table parse is enough — no `trafilatura` needed. Normalises every row to:

```python
class DiscoverySignal(Base):
    id, symbol, source_key, signal_type,
    # "TOP_GAINER" | "TOP_LOSER" | "52W_HIGH" | "52W_LOW"
    # | "MOST_ACTIVE" | "ANALYST_UPGRADE" | "ANALYST_DOWNGRADE"
    rank, value, detected_at
```

**Wire-in:**

- Any symbol in a `DiscoverySignal` that isn't already in `stocks` is inserted with
  `is_active=False` — the same on-ramp §5.1 uses for the full exchange list — so entity
  linking and, eventually, scoring can pick it up without a code change.
- A small `discovery_score` feeds `fit_short` in §7.2: a fresh 52-week high or a
  top-gainer appearance landing the same day as a positive catalyst is corroboration,
  not noise, and a lone appearance with no catalyst behind it is a much weaker signal
  than a corroborated one.
- Runs on the same cadence as `ingest_news` (§10) — no LLM involved, purely a scrape +
  upsert, so it's free to run often.

---

## 5. Phase 2 — Entity linking (news → ticker)

The hardest correctness problem in this plan. Get it wrong and every basket is wrong.

### 5.1 Ticker registry — `backend/data/ticker_registry.py` (new)

Backed by a new table so it grows without code edits:

```python
class TickerAlias(Base):
    id, stock_id, alias, alias_type, is_ambiguous
    # alias_type: "legal_name" | "common" | "brand" | "ticker" | "abbrev"
```

Seed it from `pipeline/seed.py`'s 12 names plus generated variants:

| Stock | Aliases |
|---|---|
| `TCS.NS` | Tata Consultancy Services, TCS, Tata Consultancy |
| `RELIANCE.NS` | Reliance Industries, RIL, Reliance |
| `HDFCBANK.NS` | HDFC Bank, HDFCB |
| `LT.NS` | Larsen & Toubro, L&T, LT |
| `ITC.NS` | ITC, ITC Ltd |

Then expand the universe properly: load the **NSE + BSE full equity lists** (published
as CSV by both exchanges) into `stocks` with `is_active=False`, so news can link to any
listed company while the scoring pipeline still only spends LLM tokens on the active
universe. §4.8's discovery scraper feeds the same on-ramp continuously — any ticker
that shows up on a gainers/losers/52-week list gets inserted here too, not just names
found in article text. This directly fixes gap 1.2.6.

### 5.2 Linker — `backend/nlp/entity_linker.py` (new)

Three-tier cascade, cheapest first:

1. **Exact alias match** (normalised, word-boundary regex over title + first 1000 chars
   of body) → confidence 0.95.
2. **Fuzzy match** via `rapidfuzz.process.extractOne`, threshold ~88 → confidence
   0.6–0.85 scaled by the ratio. Catches "Larsen and Toubro" vs "Larsen & Toubro".
3. **LLM disambiguation** — only for articles where tiers 1–2 found nothing, or found an
   alias flagged `is_ambiguous`. One Groq call returning strict JSON:
   `{"tickers": [{"symbol": "...", "confidence": 0.0-1.0, "is_primary": bool}]}`.

**Ambiguity traps to handle explicitly.** "ITC" is a company *and* an abbreviation.
"Reliance" spans Reliance Industries, Reliance Power, Reliance Infrastructure. "SBI"
covers SBI Bank, SBI Life, SBI Cards. Mark these `is_ambiguous=True` so they always
escalate to tier 3 rather than silently mislinking.

**Primary vs mentioned.** An article about HDFC Bank's results that quotes an ICICI
analyst is *primary* HDFC, *mentioned* ICICI. Only primary mentions should move a
basket; mentioned ones are context. This flag is load-bearing.

### 5.3 Schema

```python
class NewsMention(Base):
    __table_args__ = (UniqueConstraint("article_id", "stock_id"),)
    id, article_id, stock_id
    confidence   = Column(Float)
    is_primary   = Column(Boolean, default=False)
    matched_via  = Column(String(16))   # "exact" | "fuzzy" | "llm"
    matched_text = Column(String(255))  # the literal span that matched — audit trail
```

### 5.4 Validation

Hand-label 200 articles (ticker + primary flag) into
`backend/tests/fixtures/entity_linking_gold.json`. **Target: ≥0.90 precision on primary
mentions.** Precision matters far more than recall here — a missed article costs one
signal; a mislinked one puts the wrong stock in a basket.

---

## 6. Phase 3 — News enrichment (the catalyst model)

This is what makes basket assignment more than a technicals re-skin.

### 6.1 Event taxonomy — `backend/nlp/event_taxonomy.py` (new)

Each event type carries a **default durability** — how many days its effect plausibly
persists. This single table is the bridge from "news" to "time horizon".

| `event_type` | Typical direction | Durability (days) | Routes toward |
|---|---|---|---|
| `EARNINGS_BEAT` / `EARNINGS_MISS` | ± | 20–60 | Swing / Medium |
| `GUIDANCE_RAISE` / `GUIDANCE_CUT` | ± | 40–120 | Medium |
| `MA_ACQUISITION` | + (target), ? (acquirer) | 30–180 | Swing / Medium |
| `ORDER_WIN` / `CONTRACT` | + | 20–90 | Swing |
| `CAPEX_EXPANSION` | + | 120–540 | Long |
| `NEW_PRODUCT_LAUNCH` | + | 30–180 | Medium / Long |
| `ANALYST_UPGRADE` / `DOWNGRADE` | ± | 3–10 | Short |
| `INDEX_INCLUSION` / `EXCLUSION` | ± | 5–15 | Short |
| `REGULATORY_PROBE` / `FRAUD_ALLEGATION` | − | 90–540 | **Avoid** |
| `LITIGATION` | − | 60–360 | Avoid / Watch |
| `MANAGEMENT_CHANGE` | ? | 60–180 | Medium |
| `DIVIDEND_BUYBACK` | + | 10–30 | Short / Income |
| `CREDIT_RATING_CHANGE` | ± | 30–120 | Medium |
| `MACRO_POLICY` | ± (sector-wide) | 20–90 | Medium (sector tilt) |
| `PROMOTER_PLEDGE_STAKE` | ± | 30–120 | Medium / Avoid |
| `SOCIAL_BUZZ_RUMOUR` | ? | 1–3 | **Speculative** |

Durability is a *prior*. The LLM may override it per article within a clamped range
(±50%); the prior is what keeps the system sane when the LLM is unavailable. §12.4 then
makes these priors **learn from realised returns** instead of staying hand-set forever.

### 6.2 Analyst — `backend/agent/news_analyst.py` (new)

One LLM call per **article** (not per article×ticker — batch the tickers into the
prompt), returning strict JSON:

```json
{
  "event_type": "ORDER_WIN",
  "direction": "positive",
  "magnitude": 0.7,
  "durability_days": 45,
  "affected_tickers": ["LT.NS"],
  "is_speculative": false,
  "is_price_moving": true,
  "one_line": "L&T wins ₹15,000cr offshore contract, ~4% of order book.",
  "confidence": "HIGH"
}
```

Implementation notes, learned from the existing `agent/parser.py`:

- The current regex `===SCORES_START===` block works but is brittle. For new calls, use
  Groq's `response_format={"type": "json_object"}` and validate with a Pydantic model.
  Keep a regex fallback for models that ignore the flag.
- **Cost control:** batch 5–10 articles per call. At ~40 articles/hour across 9 sources
  this is ~5 calls/hour, well inside Groq's free tier.
- **Fallback without an LLM:** keyword rules per event type
  (`"bags order" | "wins contract" → ORDER_WIN`) + VADER for direction. Lower accuracy,
  fully deterministic, keeps the repo runnable with zero API keys — the same principle
  `_heuristic_score()` already establishes.

### 6.3 Novelty scoring

Without this, a story repeated by six outlets over three days reads as six catalysts.

```
novelty = 1.0    if no similar article in 7 days
        = 0.3    if a similar article exists (SimHash)
        = 0.1    if this ticker had ≥3 similar in 48h
```

Feed novelty into `magnitude` as a multiplier before the basket engine sees it.

### 6.4 Schema

```python
class NewsAnalysis(Base):
    id, article_id (unique), event_type, direction, magnitude,
    durability_days, novelty, is_speculative, is_price_moving,
    one_line, confidence, model_used, analyzed_at
```

### 6.5 Per-stock catalyst rollup — `backend/signals/catalyst.py` (new)

Collapses N articles into the handful of numbers the scorer and router consume:

```python
def build_catalyst_features(stock_id: int, as_of: date) -> dict:
    return {
        "catalyst_score_short":  ...,  # Σ over articles with durability ≤ 10d
        "catalyst_score_medium": ...,  # 10d < durability ≤ 90d
        "catalyst_score_long":   ...,  # durability > 90d
        "dominant_event_type":   ...,
        "negative_flag":         ...,  # any FRAUD/PROBE/LITIGATION in 90d
        "speculative_flag":      ...,
        "news_volume_7d":        ...,
        "news_volume_zscore":    ...,  # vs this stock's own 90d baseline
        "avg_source_tier":       ...,
        "top_catalysts":         [...],# 3 one-liners for UI + LLM rationale
    }
```

Each article contributes with **time decay**:

```
weight = magnitude × direction × novelty
       × exp(-age_days / durability_days)
       × source_tier_weight        # tier1=1.0, tier2=0.8, tier3=0.5
       × mention_confidence
       × (1.0 if is_primary else 0.35)
```

The `exp(-age / durability)` term is the whole idea in one line: a fraud probe
(durability 300) still weighs ~0.9 after a month; an analyst upgrade (durability 5) is
down to ~0.002. **Short-term and long-term baskets fall out of the same corpus, weighted
differently.**

### 6.6 Wire into existing signals

In `backend/signals/aggregator.py`, extend `build_signal_context()` to merge
`build_catalyst_features()` into the returned dict — it already passes everything through
`_clean()`, so NaN handling is covered. Then extend `backend/agent/prompt_builder.py`
with a `RECENT CATALYSTS` section so the existing 1d/1w/1m scores become
catalyst-aware. No change needed to `agent/parser.py`.

---

## 7. Phase 4 — The basket engine

### 7.1 Taxonomy — `backend/baskets/definitions.py` (new)

| Basket | Horizon | Thesis | Rebalance |
|---|---|---|---|
| `SHORT_TERM_MOMENTUM` | 1–10 trading days | Fresh short-durability catalyst + technical confirmation + volume | Daily |
| `SWING_EVENT` | 2–8 weeks | Medium-durability corporate event still playing out | Every 2–3 days |
| `MEDIUM_TERM_TREND` | 1–6 months | Trend + improving fundamentals + supportive news flow | Weekly |
| `LONG_TERM_COMPOUNDER` | 6–24 months | Fundamentals-led; news is confirmation, never the trigger | Monthly |
| `HIGH_RISK_SPECULATIVE` | 1–15 days | Rumour/social-buzz spikes. Explicitly labelled high risk, hard-capped | Daily |
| `AVOID_WATCH` | n/a | Negative durable catalyst — fraud, probe, litigation, guidance cut | Daily |
| `INCOME_DEFENSIVE` *(optional)* | 6m+ | Dividend/buyback, low beta, stable earnings | Monthly |

### 7.2 Routing algorithm — `backend/baskets/classifier.py` (new)

Run in order. Gates first — they are cheap and they prevent the embarrassing outputs.

**Step 1 — Hard exclusion gates**

```
if negative_flag and dominant_event severity is high  → AVOID_WATCH (stop)
if avg_daily_turnover < LIQUIDITY_FLOOR               → excluded (stop)
if price_history_days < 60                            → excluded (stop)
if data_staleness > 3 days                            → excluded (stop)
```

**Step 2 — Speculative gate**

```
if speculative_flag and avg_source_tier > 2.5 and no tier-1 corroboration
    → HIGH_RISK_SPECULATIVE (stop)
```

**Step 3 — Horizon fit scores** (0–1, computed for every stock, not mutually exclusive)

```
fit_short  = 0.45·norm(catalyst_score_short)
           + 0.25·technical_momentum      # RSI 50-70, MACD hist > 0, price > 5d MA
           + 0.20·norm(volume_zscore)
           + 0.10·norm(score_1d)

fit_swing  = 0.45·norm(catalyst_score_medium)
           + 0.20·event_durability_fit    # 10d < durability ≤ 60d
           + 0.20·norm(score_1w)
           + 0.15·technical_trend

fit_medium = 0.30·norm(catalyst_score_medium)
           + 0.30·norm(score_1m)
           + 0.25·trend_quality           # price > 50d MA > 200d MA
           + 0.15·fundamental_momentum    # revenue growth, EPS trend

fit_long   = 0.45·fundamental_quality     # PE vs sector, EPS, revenue growth, ROE
           + 0.25·norm(catalyst_score_long)
           + 0.20·norm(score_1m)
           + 0.10·(1 − distance_from_52w_low_normalised)
```

**Step 4 — Assign**

- Pick `argmax(fit_*)`, but require `fit >= MIN_FIT_THRESHOLD` (start at 0.55) — an
  empty basket is a correct answer, a padded one is not.
- Allow a stock in **at most 2 baskets**, and only if the second fit is ≥ 0.70 and the
  two horizons are adjacent (short+swing ok; short+long is a contradiction, block it).
- `LONG_TERM_COMPOUNDER` additionally requires a **fundamental quality gate** (positive
  EPS, revenue growth > 0, PE below a sector cap) regardless of fit score. A long-term
  basket driven by a news spike is exactly the failure mode to design out.

**Step 5 — Conviction**

```
conviction = 0.35·fit
           + 0.25·llm_confidence        # HIGH=1.0, MEDIUM=0.6, LOW=0.3
           + 0.20·corroboration_factor  # distinct tier-1/2 sources on the thesis
           + 0.20·signal_agreement      # do technicals, fundamentals, news agree?

HIGH ≥ 0.75 · MEDIUM ≥ 0.55 · LOW otherwise
```

`signal_agreement` deserves emphasis: when news is bullish but technicals are breaking
down, that disagreement should *lower* conviction rather than average away. Compute it
as `1 − stdev(normalised component signals)`. §12.3 turns the same disagreement into a
first-class product surface.

**Step 6 — Weights** — `backend/baskets/builder.py` (new)

```
raw_weight     = conviction × fit
weight         = raw_weight / Σ raw_weight        # normalise to 100%
cap per name   = 20%  (short-term baskets: 15%)
cap per sector = 35%
```

Redistribute the overflow from capped names proportionally, iterating until stable (2–3
passes is enough). Sector comes from `Stock.sector`, already populated by
`pipeline/seed.py`.

### 7.3 Schema — `backend/models.py`

```python
class Basket(Base):
    id, key (unique), name, description,
    horizon_label, min_holding_days, max_holding_days,
    risk_level, is_active

class BasketSnapshot(Base):
    __table_args__ = (UniqueConstraint("basket_id", "snapshot_date"),)
    id, basket_id, snapshot_date, generated_at,
    holdings_count, avg_conviction, notes, engine_version

class BasketHolding(Base):
    id, snapshot_id, stock_id,
    rank, weight, fit_score, conviction_score, conviction_label,
    entry_thesis            # Text — the human-readable why
    primary_event_type
    supporting_article_ids  # JSON list → clickable citations in the UI
    target_horizon_days
    thesis_expiry_date      # §12.2 — when the catalyst decays past useful
    bear_case               # §12.5 — the adversarial counter-argument
    is_new                  # entered this rebalance?
    previous_weight         # for the churn view
```

Mirror the `DailyScore` idempotency pattern from `pipeline/runner.py::_save_score`:
delete the existing snapshot for `(basket, date)` before inserting the new one.

### 7.4 Thesis generation

Each holding needs a sentence a human can evaluate. Two modes:

- **Template (no LLM):** `"{name} enters {basket} on {event_type} ({one_line}); RSI {rsi}, catalyst score {x}, conviction {label}."`
- **LLM:** one batched call per basket generating all theses at once, grounded strictly
  in the supplied features and article one-liners, with an explicit "do not invent facts
  not present above" instruction. Store `supporting_article_ids` so every claim is
  traceable back to a source URL — this is what makes the output auditable rather than a
  black box.

### 7.5 Orchestration — `backend/pipeline/basket_runner.py` (new)

```python
def build_baskets(as_of: date | None = None, basket_keys: list[str] | None = None) -> list[dict]
```

Order: ensure fresh `DailyScore` → build catalyst features for every stock with a primary
mention in the window → run the classifier → build snapshots → generate theses → run the
bear-case pass (§12.5).

---

## 8. Phase 5 — API surface

### 8.1 `backend/routers/baskets.py` (new)

| Method | Path | Auth | Returns |
|---|---|---|---|
| `GET` | `/api/v1/baskets/` | public | All baskets + latest snapshot metadata |
| `GET` | `/api/v1/baskets/{key}` | public | Latest snapshot: holdings, weights, theses, citations |
| `GET` | `/api/v1/baskets/{key}/history?days=90` | public | Snapshot series for the churn/perf view |
| `GET` | `/api/v1/baskets/{key}/diff?date=` | public | What entered/exited/re-weighted (§12.7) |
| `GET` | `/api/v1/baskets/stock/{symbol}` | public | Which baskets this stock is in, and why |
| `POST` | `/api/v1/baskets/rebuild` | **auth** | Force a rebuild (expensive — mirror `pipeline.py` gating) |

### 8.2 Extend `backend/routers/news.py`

```
GET /api/v1/news/                 # ← finally returns real rows (fixes gap 1.2.2)
      ?limit&offset&source&event_type&ticker&since&sentiment
GET /api/v1/news/{symbol}         # keep, but read from DB first, live-fetch on miss
GET /api/v1/news/trending         # tickers ranked by news_volume_zscore (24h/7d)
GET /api/v1/news/article/{id}     # full article + analysis + linked tickers
GET /api/v1/news/threads          # §12.1 narrative threads, ranked by momentum
GET /api/v1/news/threads/{id}     # one storyline's full timeline
```

Keep the existing public/gated split that `routers/stocks.py` documents: **cached DB
reads are public; anything that spends LLM or market-data quota requires Supabase auth.**
Add `POST /api/v1/pipeline/ingest-news` (auth or `CRON_SECRET`) following the exact dual
POST/GET pattern already in `routers/pipeline.py`.

### 8.3 Schemas — `backend/schemas.py`

Add `BasketRead`, `BasketSnapshotRead`, `BasketHoldingRead`, `BasketDiff`,
`NewsArticleWithAnalysis`, `NarrativeThreadRead`, `TrendingTicker`, `IngestReport`,
`RebuildBasketsRequest`.

---

## 9. Phase 6 — Frontend

### 9.1 New pages

**`frontend/src/pages/Baskets.jsx`** — the headline feature.

```
┌────────────────────────────────────────────────────────────┐
│  Baskets                       [Rebuilt 2h ago] [Rebuild]  │
├────────────────────────────────────────────────────────────┤
│  ┌──────────┐┌──────────┐┌──────────┐┌──────────┐          │
│  │SHORT TERM││  SWING   ││  MEDIUM  ││LONG TERM │  ← tabs  │
│  │ 1-10d  8 ││ 2-8w   6 ││ 1-6m   9 ││ 6-24m 11 │          │
│  └──────────┘└──────────┘└──────────┘└──────────┘          │
│                                                            │
│  ⚠ AVOID / WATCH (3)          🎲 SPECULATIVE (2)  high risk│
├────────────────────────────────────────────────────────────┤
│  # │ Stock      │ Weight │ Conviction │ Catalyst           │
│  1 │ LT.NS      │ 14.2%  │ ●●● HIGH   │ Order win  [NEW]   │
│    │ L&T wins ₹15,000cr offshore contract, ~4% of book.    │
│    │ ⏳ thesis decays in 31d  ·  ↳ 3 sources: MC, ET, BS   │
│    │ 🐻 Bear case: order book concentration in one client. │
│  2 │ TCS.NS     │ 11.8%  │ ●●○ MED    │ Guidance raise     │
└────────────────────────────────────────────────────────────┘
```

Non-negotiable UI elements:

- **Citations on every holding.** The article links are what separate this from a random
  number generator. Make them one click away.
- **Risk labelling on `HIGH_RISK_SPECULATIVE` and `AVOID_WATCH`** — visually distinct,
  never in the same tab strip styling as the core four.
- **A visible "as of" timestamp.** Stale baskets presented as live is the worst failure
  mode of a system like this.

**`frontend/src/pages/NewsFeed.jsx`** — filterable market news, each item showing
event-type chip, direction arrow, linked tickers, source tier badge.

**`frontend/src/pages/Narratives.jsx`** — §12.1 story threads, ranked by momentum.

### 9.2 New components

```
components/baskets/BasketTabs.jsx        BasketCard.jsx
components/baskets/HoldingRow.jsx        ConvictionMeter.jsx
components/baskets/WeightBar.jsx         BasketChurn.jsx
components/baskets/HalfLifeClock.jsx     BearCasePanel.jsx     # §12.2, §12.5
components/news/NewsCard.jsx             EventTypeBadge.jsx
components/news/SentimentPill.jsx        TrendingTickers.jsx
components/news/NarrativeTimeline.jsx    DivergenceRadar.jsx   # §12.1, §12.3
```

Reuse the existing `components/ui/{Card,Badge,Button,Skeleton,Sparkline}.jsx` — the
design language is already established there.

### 9.3 Modify

- `frontend/src/App.jsx` — add `/baskets`, `/baskets/:key`, `/news`, `/narratives`.
- `frontend/src/components/layout/AppShell.jsx` — nav entries (already has uncommitted
  local changes; rebase carefully).
- `frontend/src/pages/StockDetailPage.jsx` — add a **Catalysts** tab: recent analysed
  news for that ticker + which baskets it sits in.
- `frontend/src/pages/Dashboard.jsx` — replace the `score_1m`-sorted `TopPicks` with a
  basket-aware summary strip.
- `frontend/src/services/api.js` — add `getBaskets`, `getBasket`, `getBasketHistory`,
  `getBasketDiff`, `getBasketsForStock`, `getNews`, `getNarratives`,
  `getTrendingTickers`, `rebuildBaskets`. The existing axios instance already attaches
  the Supabase token, so gated calls work unchanged.

### 9.4 Demo mode

`frontend/src/data/demoAnalysis.js` and `DEMO_STOCKS` already provide a no-backend path.
Add `demoBaskets.js` so the baskets page renders for a visitor with no API keys —
consistent with how the project already handles the demo experience.

---

## 10. Phase 7 — Scheduling

Extend `backend/pipeline/scheduler.py`:

| Job | Cadence | Cost |
|---|---|---|
| `ingest_news` | every 30 min, 08:00–20:00 IST weekdays | Free (RSS) |
| `analyze_news` | every 60 min | ~5–10 Groq calls |
| `run_pipeline` (existing) | 20:30 IST daily | 1 Groq call per active ticker |
| `build_baskets` | 21:00 IST daily (after scoring) | 4–7 Groq calls (theses + bear cases) |
| `evaluate_performance` | 21:30 IST daily | Free |
| `recalibrate_durability` | weekly, Sunday 02:00 IST | Free (§12.4) |

For the serverless path, mirror the existing Vercel Cron pattern — `main.py` already
skips APScheduler when `VERCEL` is set, and `routers/pipeline.py` already shows the
`CRON_SECRET`-authenticated `GET` variant. Add cron entries to `vercel.json` for each new
job and reuse that exact auth check.

**Add a `PipelineRun` table** (`job_name`, `started_at`, `finished_at`, `status`,
`items_processed`, `error`) and surface the last run of each job on the frontend. With
six interdependent jobs, "why is the basket stale?" becomes unanswerable without it.

---

## 11. Phase 8 — Performance tracking & backtesting

A basket system nobody measures is a basket system nobody should trust.

### 11.1 Forward tracking — `backend/baskets/performance.py` (new)

Daily job: for every `BasketSnapshot` older than its horizon, compute weighted return
from entry price to current, benchmarked against NIFTY 50 (`^NSEI` via yfinance).

```python
class BasketPerformance(Base):
    id, snapshot_id, evaluated_on, days_elapsed,
    weighted_return_pct, benchmark_return_pct, alpha,
    hit_rate,        # % of holdings positive
    best/worst_holding_id
```

Surface per basket: return vs benchmark, hit rate, average holding period, churn.

### 11.2 Backtest harness — `backend/scripts/backtest_baskets.py` (new)

Replay historical news + prices through the classifier to tune weights. Two rules that
separate a real backtest from a self-congratulatory one:

- **Point-in-time only.** Use `NewsArticle.published_at`, never `collected_at`, and cut
  fundamentals at their report date. Lookahead bias is trivially easy here.
- **Costs and slippage.** Model brokerage + STT + realistic slippage, especially for the
  short-term baskets where turnover is highest.

Report per basket: total/annualised return, Sharpe, max drawdown, hit rate, turnover.

### 11.3 Evaluating the classifier itself

- **Ablation:** run with news features off. If baskets don't improve with news on, the
  entire enhancement isn't earning its complexity — find that out early.
- **Event-study:** average abnormal return over t+1…t+30 by `event_type`. This
  empirically validates (or corrects) the durability priors in §6.1, and is the data
  source for the self-calibration loop in §12.4.

---

## 12. Signature features — the novelty layer

Everything above is a well-built version of a known idea. This section is what makes the
project distinctive in a demo, a viva, or a portfolio review. Each feature is scoped to
be buildable on the infrastructure Phases 1–8 already require — none of them needs a new
data source or a paid API.

**Pick two or three.** All seven is a different project. §12.1, §12.2 and §12.3 give the
most visible payoff per unit of work.

---

### 12.1 Narrative Threads — stories, not headlines

**The idea.** Every other news dashboard treats articles as independent events. Markets
don't work that way: a story *builds* (rumour → confirmation → analyst reaction →
quantified impact) or *dies*. Cluster related articles into a **narrative thread** and
track whether that thread is accelerating or decaying — then trade the thread, not the
headline.

**Implementation** — `backend/nlp/narrative.py` (new):

- Represent each article as TF-IDF over title + first 500 chars (scikit-learn), or
  `pgvector` embeddings if you want it sharper later.
- Incremental clustering: for each new article, cosine-compare against threads active in
  the last 14 days for the same primary ticker. Above `THREAD_SIMILARITY_THRESHOLD`
  (~0.62) join the thread; otherwise open a new one.
- Compute per thread, per day:

```
thread_velocity     = articles_today / mean(articles_per_day_last_7d)
thread_breadth      = distinct sources carrying it
thread_escalation   = max(source_tier_weight) improving over time?
                      (blog → mainstream → exchange filing = confirmation ladder)
thread_stage        = RUMOUR | BUILDING | PEAK | FADING | RESOLVED
```

- `thread_stage` from a simple state machine over velocity + tier escalation. A thread
  that jumps from tier-3-only to a tier-1 exchange filing is a **confirmation event** —
  historically the highest-value moment in the arc.

```python
class NarrativeThread(Base):
    id, root_article_id, primary_stock_id, title,
    first_seen_at, last_seen_at, article_count,
    stage, velocity, breadth, peak_velocity, is_active

class ThreadMembership(Base):
    thread_id, article_id, similarity, added_at
```

**Feeds the basket engine:** `thread_stage == BUILDING` is a strong short-term signal;
`PEAK` is a warning that the move is priced in; `FADING` should shrink a weight, not grow
it. Add `thread_stage_factor` to the `fit_short` and `fit_swing` formulas in §7.2.

**Feeds the UI:** `/narratives` shows a timeline per story — "Day 1: rumour in a blog →
Day 3: ET picks it up → Day 5: exchange filing confirms". That visual is the single most
demo-able thing in this plan.

---

### 12.2 The Catalyst Half-Life Clock — a thesis with an expiry date

**The idea.** Recommendations everywhere are static: a stock is "a buy" indefinitely.
But §6.5 already models each catalyst as decaying with `exp(-age / durability)`. Surface
that decay directly — every holding carries a **live, visibly shrinking conviction bar
and an expiry date**.

**Implementation:**

- `BasketHolding.thesis_expiry_date = entry_date + durability_days` (already in the
  §7.3 schema).
- Recompute `current_catalyst_weight` on every read — no job needed, it is a pure
  function of elapsed time.
- Auto-exit rule in `baskets/classifier.py`: when decayed weight drops below
  `EXIT_DECAY_FLOOR` (~0.25 of entry) and no new catalyst has landed, the holding exits
  with reason `CATALYST_DECAYED` rather than lingering.
- `HalfLifeClock.jsx` renders a ring/bar that visibly drains toward expiry.

**Why it matters.** It makes the system's *reasoning about time* visible, which is the
whole premise of splitting into horizon baskets in the first place. It also builds in
honest exits — the discipline most retail-facing tools conspicuously lack. Cheap to
build (the maths already exists in §6.5), high visual payoff.

---

### 12.3 Divergence Radar — where the crowd and the tape disagree

**The idea.** The project already collects two independent sentiment streams that nobody
currently compares: **Reddit retail chatter** (`data/sentiment_fetcher.py`) and
**tier-1/2 press coverage** (Phase 1). The interesting stocks aren't where they agree —
they're where they **diverge**.

**Four quadrants** — `backend/signals/divergence.py` (new):

| | Press positive | Press negative / silent |
|---|---|---|
| **Crowd positive** | Consensus bull — likely priced in | 🔥 **Retail hype** — speculative gate |
| **Crowd negative** | 🔍 **Under-followed** — press sees it, crowd hasn't | Consensus bear |

Add a third axis — **price action** — for the highest-value signal of all: news
positive + price falling = the market disbelieves the story (or it was already priced).

```
divergence_score = zscore(reddit_compound) − zscore(press_sentiment)
tape_divergence  = zscore(press_sentiment) − zscore(return_5d)
```

**Feeds the engine:** high `divergence_score` (crowd hot, press cold) forces the
`HIGH_RISK_SPECULATIVE` route regardless of fit — a much more principled speculative gate
than §7.2 Step 2's source-tier heuristic alone. Negative `tape_divergence` lowers
conviction: the tape is voting against the narrative.

**Feeds the UI:** `DivergenceRadar.jsx` — a scatter of the universe on
crowd-vs-press axes, quadrants labelled, clickable. One glance, whole market.

**Why it matters.** It uses an asset the project already has and currently wastes, and
it produces genuinely non-obvious output — the kind of thing a reviewer stops on.

---

### 12.4 Self-calibrating durability — the priors learn

**The idea.** The durability table in §6.1 is hand-written guesswork. §11.3's event-study
already computes realised abnormal returns per event type. Close the loop: **let the
system re-derive its own priors from what actually happened.**

**Implementation** — `backend/nlp/calibration.py` (new), weekly job:

1. For every `NewsAnalysis` older than 90 days, pull the abnormal return series
   (stock return − NIFTY return) for t+1…t+90 from the entry date.
2. Per `event_type`, fit the decay: find the horizon at which cumulative abnormal return
   stops growing — the **empirical half-life**.
3. Write it to a new `EventTypeCalibration` table (`event_type`, `sample_size`,
   `measured_durability_days`, `mean_abnormal_return`, `hit_rate`, `updated_at`).
4. `event_taxonomy.py` reads the calibrated value when `sample_size ≥ 30`, else falls
   back to the hardcoded prior. Blend with a shrinkage factor so 30 samples don't
   override a sensible prior outright:
   `durability = (n·measured + k·prior) / (n + k)`, k ≈ 20.

**Ship a "prior vs measured" table in the UI.** Showing that the system *learned*
`ORDER_WIN` decays in 28 days rather than the assumed 45 — from its own data — is a
substantially stronger claim than any static heuristic.

**Why it matters.** It converts the project from a rules engine into a system that
improves with time on. It is also honest: some event types will show *no* edge, and
saying so is more credible than pretending everything works.

> Needs ~6 months of accumulated news history to produce meaningful numbers. Build the
> plumbing early (it is cheap) so the data accrues while you work on everything else.

---

### 12.5 The Bear Case Engine — an adversary in the loop

**The idea.** LLMs asked to justify a pick will always find a justification. So run a
**second, adversarial pass**: given the same evidence, argue *against* the holding.
Store both. Show both.

**Implementation** — `backend/agent/bear_case.py` (new):

- After thesis generation (§7.4), one batched call per basket:
  *"For each holding below, state the single strongest reason this thesis fails, using
  only the supplied evidence. If you cannot find a substantive risk, say NONE."*
- Store in `BasketHolding.bear_case`.
- **Conviction haircut:** when the bear case cites a *quantified* risk present in the
  features (valuation above sector, negative tape divergence, single-client
  concentration), reduce conviction by up to 15%.
- A holding where the bear case is `NONE` **and** signals agree is flagged
  `HIGH_CONVICTION` — earned, not asserted.
- No-LLM fallback: template bear cases from feature thresholds
  (`PE > sector_p75` → "trading at a premium to sector"; `rsi > 70` → "extended,
  vulnerable to mean reversion").

**Why it matters.** Every AI stock tool on GitHub outputs confident bull cases. Showing
the counter-argument next to the pick is a genuine differentiator, it is intellectually
honest, and it directly mitigates the sycophancy failure mode that makes LLM
recommendations untrustworthy.

---

### 12.6 Second-order catalysts — the peer graph

**The idea.** News about one company moves others. An order win for L&T is news for its
cement and steel suppliers. A regulatory crackdown on one NBFC is news for all of them.
Nobody's retail tool models this; **propagate catalysts across a relationship graph.**

**Implementation** — `backend/nlp/peer_graph.py` (new), using `networkx`:

Edges, cheapest to build first:

1. **Sector peers** — free, `Stock.sector` is already populated. Damping 0.15.
2. **Price correlation** — 90-day rolling return correlation > 0.6. Free from yfinance
   data already being fetched. Damping ∝ correlation.
3. **Co-mention** — companies appearing together in articles more than chance. Free,
   falls out of the `NewsMention` table. Damping ∝ PMI.
4. **Supply chain** — LLM-extracted from article text ("X supplies to Y"), stored in a
   `PeerEdge` table with `edge_type` and `strength`. Highest value, most work.

```
second_order_catalyst[peer] = Σ over sources:
    primary_catalyst[source] × edge_strength × damping[edge_type]
```

Cap second-order contribution at 30% of a stock's total catalyst score — the whole point
is that it's a hint, not a thesis — and mark it distinctly in the UI ("via LT.NS order
win").

**Why it matters.** It surfaces names that never appear in the news themselves, which is
exactly where an information edge plausibly lives. It also produces a genuinely
interesting visual: a market graph lighting up as a catalyst propagates outward.

---

### 12.7 Receipts — the time machine

**The idea.** Make every past call inspectable. `BasketSnapshot` is already
date-partitioned, so the data is there — just expose it.

- `GET /baskets/{key}/diff?date=` — what entered, exited, re-weighted, and **why** each
  change happened (`NEW_CATALYST`, `CATALYST_DECAYED`, `CONVICTION_DROP`,
  `GATE_TRIGGERED`).
- A `/baskets/history` view: scrub a date slider, see the basket exactly as it was, with
  the articles that were available *then*, and what the stock did after.
- Public accuracy scorecard per basket: hit rate, alpha, average holding period — shown
  whether or not the numbers flatter the system.

**Why it matters.** Nearly every AI stock project shows only its current output, which
is unfalsifiable by construction. Publishing your own track record — including the
misses — is the most credible thing this project can do, and it costs almost nothing to
build on top of §11.

---

### 12.8 Effort vs payoff

| Feature | Effort | Demo impact | Depends on |
|---|---|---|---|
| §12.2 Half-Life Clock | **Low** | **High** | §6.5 (maths already there) |
| §12.3 Divergence Radar | **Low** | **High** | Existing Reddit + Phase 1 |
| §12.7 Receipts | Low | Medium-high | §11 |
| §12.5 Bear Case Engine | Low-med | High | §7.4 |
| §12.1 Narrative Threads | Medium | **Very high** | Phase 1 corpus |
| §12.6 Peer Graph | Medium-high | High | §5 mentions |
| §12.4 Self-calibration | Medium | High (needs time) | §11.3 + 6mo history |

**Recommended cut for a strong build:** §12.2 + §12.3 + §12.1, with §12.7 folded in
because it is nearly free once §11 exists.

---

## 13. Phase 10 — Hardening

### 13.1 Scraping etiquette (do this properly)

- **Prefer RSS/APIs over HTML scraping.** Every source in §4.1 is chosen because it
  publishes a feed.
- **Honour `robots.txt`** — use `urllib.robotparser`, cache per domain.
- Identify honestly via `NEWS_USER_AGENT` (config already has it) with a contact URL.
- Rate limit per domain (1 req / 2s), exponential backoff on 429/503.
- **Store links and short excerpts; don't redistribute full article text to users.**
  Full text may be kept internally for analysis; the API should return the summary and a
  link out. This is both the legal-safe and the good-citizen position.
- Cache aggressively (ETag/Last-Modified from §4.2) — refetching unchanged feeds is pure
  waste on both sides.

### 13.2 Cost control

- Hard daily cap on LLM calls (`MAX_LLM_CALLS_PER_DAY`), tracked in `PipelineRun`.
- Batch aggressively (§6.2).
- Skip re-analysis of articles with `processed_at` set.
- Cache catalyst features per `(stock, date)`.
- Keep every deterministic fallback working — the repo must stay runnable with zero API
  keys, exactly as `_heuristic_score()` does today.

### 13.3 Failure modes to design for

| Failure | Handling |
|---|---|
| A news source dies | Log + skip; ingest report shows zero for that source |
| LLM returns malformed JSON | Pydantic validation → retry once → keyword fallback |
| Entity linker mislinks | `matched_text` audit column + confidence floor + manual override table |
| A basket ends up empty | Show "no qualifying names" — never pad to hit a count |
| Stale data on the frontend | Always render "as of", warn above a staleness threshold |
| yfinance rate limit | Backoff + reuse cached prices, flag staleness |
| Narrative thread runaway | Cap thread size; force-close threads inactive 14d |

### 13.4 Config additions — `backend/config.py`

```python
NEWS_SOURCES_ENABLED: list[str] = ["moneycontrol_markets", "et_markets", ...]
NEWS_INGEST_INTERVAL_MINUTES: int = 30
NEWS_RETENTION_DAYS: int = 180
NEWS_MAX_ARTICLES_PER_RUN: int = 200

ENTITY_LINK_FUZZY_THRESHOLD: int = 88
ENTITY_LINK_USE_LLM: bool = True

FINBERT_ENABLED: bool = False
MAX_LLM_CALLS_PER_DAY: int = 500

# Free API fallbacks (§4.7)
NSE_LIBS_ENABLED: bool = False          # jugaad-data / nsepython bhavcopy pulls
TWELVEDATA_API_KEY: str | None = None   # NSE-aware price fallback
MARKETAUX_API_KEY: str | None = None    # entity-tagged news corroboration
NEWSDATA_API_KEY: str | None = None     # backup news source
DISCOVERY_SOURCES_ENABLED: list[str] = ["nse_top_movers", "moneycontrol_top_gainers"]
DISCOVERY_INTERVAL_MINUTES: int = 30

BASKET_MIN_FIT_THRESHOLD: float = 0.55
BASKET_MAX_HOLDINGS: int = 15
BASKET_MAX_WEIGHT_PER_NAME: float = 0.20
BASKET_MAX_WEIGHT_PER_SECTOR: float = 0.35
BASKET_LIQUIDITY_FLOOR_INR: float = 5_000_000
BENCHMARK_TICKER: str = "^NSEI"

# Signature features (§12)
THREAD_SIMILARITY_THRESHOLD: float = 0.62
THREAD_INACTIVE_DAYS: int = 14
EXIT_DECAY_FLOOR: float = 0.25
DIVERGENCE_SPECULATIVE_ZSCORE: float = 1.5
CALIBRATION_MIN_SAMPLES: int = 30
CALIBRATION_SHRINKAGE_K: int = 20
BEAR_CASE_ENABLED: bool = True
PEER_GRAPH_MAX_SECOND_ORDER_SHARE: float = 0.30
```

---

## 14. Compliance & disclaimers

Non-optional if anyone other than you uses this:

- Persistent disclaimer on every basket view: **research/educational output, not
  investment advice, no recommendation to buy or sell.**
- Never present a basket as a guaranteed or expected return.
- Show data-as-of timestamps and source citations everywhere.
- Keep `HIGH_RISK_SPECULATIVE` and `AVOID_WATCH` visually distinct from the core baskets
  so no one reads them as picks.
- In India, publishing stock recommendations commercially can bring SEBI Research Analyst
  obligations into scope. Keep this personal/educational, or take advice before
  monetising.

---

## 15. Testing

No test infrastructure exists yet. Add `pytest` + `pytest-asyncio` + `httpx` and:

```
backend/tests/
├── conftest.py                    # in-memory SQLite session fixture
├── fixtures/
│   ├── sample_feeds/              # saved RSS XML — no network in tests
│   ├── sample_articles/
│   └── entity_linking_gold.json   # 200 hand-labelled articles
├── test_news_crawler.py           # parsing, dedup, URL normalisation
├── test_entity_linker.py          # precision/recall vs gold set — gate at 0.90
├── test_event_classifier.py       # keyword fallback path
├── test_catalyst_features.py      # decay maths, novelty
├── test_narrative.py              # thread clustering + stage transitions (§12.1)
├── test_divergence.py             # quadrant assignment (§12.3)
├── test_basket_classifier.py      # gates, fit scores, 2-basket rule
├── test_basket_builder.py         # weight caps, sector caps, normalisation
└── test_api_baskets.py            # endpoint contracts
```

Mock every external call. The suite must pass with no API keys and no network.

---

## 16. Milestones

| # | Milestone | Delivers | Est. |
|---|---|---|---|
| **M0** | Alembic + Postgres + deps | Safe schema evolution | 1 day |
| **M1** | Crawler + dedup + persistence + discovery scraping (§4.8) | `GET /news/` returns real articles; universe auto-expands via gainers/losers/52w lists | 4–5 days |
| **M2** | Entity linking + expanded universe | Articles linked to tickers ≥0.90 precision | 3–4 days |
| **M3** | Event classification + catalyst features | Per-stock catalyst scores by horizon | 3–4 days |
| **M4** | Basket engine + snapshots | `GET /baskets/{key}` returns real holdings | 4–5 days |
| **M5** | Frontend baskets + news pages | The feature is visible and usable | 4–5 days |
| **M6** | Scheduling + run tracking | Runs unattended, observable | 2 days |
| **M7** | **Signature features** (§12.2, §12.3, §12.1) | The differentiators | 5–7 days |
| **M8** | Performance tracking + backtest + receipts | Evidence the baskets work | 4–5 days |
| **M9** | Hardening + tests + docs | Shippable | 3–4 days |

**Ship-early path:** M0 → M1 → M2 → M4 (rules-only classifier, no LLM enrichment) → M5,
then M7's §12.2 Half-Life Clock (which needs almost nothing new). That produces a working,
visibly distinctive news-driven basket page in roughly two and a half weeks; M3's event
model layers in behind the same API contract afterwards.

---

## 17. File-change summary

<details>
<summary><b>New files (~38)</b></summary>

```
backend/alembic/                          backend/alembic.ini
backend/data/news_sources.py              backend/data/news_crawler.py
backend/data/extractor.py                 backend/data/ticker_registry.py
backend/data/discovery_scraper.py §4.8    backend/data/market_data_providers.py §4.7
backend/nlp/__init__.py                   backend/nlp/entity_linker.py
backend/nlp/event_taxonomy.py             backend/nlp/text_utils.py
backend/nlp/narrative.py         §12.1    backend/nlp/calibration.py     §12.4
backend/nlp/peer_graph.py        §12.6
backend/agent/news_analyst.py             backend/agent/bear_case.py     §12.5
backend/signals/catalyst.py               backend/signals/divergence.py  §12.3
backend/baskets/__init__.py               backend/baskets/definitions.py
backend/baskets/features.py               backend/baskets/classifier.py
backend/baskets/builder.py                backend/baskets/performance.py
backend/pipeline/news_ingest.py           backend/pipeline/basket_runner.py
backend/routers/baskets.py                backend/scripts/backtest_baskets.py
backend/scripts/load_exchange_universe.py backend/tests/**  (10 files)

frontend/src/pages/Baskets.jsx            frontend/src/pages/NewsFeed.jsx
frontend/src/pages/Narratives.jsx  §12.1
frontend/src/components/baskets/**  (8)   frontend/src/components/news/**  (5)
frontend/src/data/demoBaskets.js
```
</details>

<details>
<summary><b>Modified files (~17)</b></summary>

```
backend/models.py            + Basket, BasketSnapshot, BasketHolding, NewsMention,
                               NewsAnalysis, TickerAlias, SourceState,
                               NewsArticleSource, BasketPerformance, PipelineRun,
                               NarrativeThread, ThreadMembership, PeerEdge,
                               EventTypeCalibration, DiscoverySignal §4.8
                             ~ NewsArticle: content_hash, source_tier, published_at→dt,
                               processed_at, corroboration
backend/config.py            + ~25 settings (§13.4)
backend/schemas.py           + basket/news/thread/ingest schemas
backend/main.py              + register baskets router, alembic upgrade on boot
backend/routers/api.py       + baskets router
backend/routers/news.py      ~ DB-backed listing, filters, trending, threads
backend/routers/pipeline.py  + ingest-news / build-baskets endpoints (same auth pattern)
backend/pipeline/scheduler.py+ 5 new jobs
backend/pipeline/seed.py     + seed baskets + ticker aliases
backend/signals/aggregator.py~ merge catalyst + divergence features into the context
backend/agent/prompt_builder.py ~ RECENT CATALYSTS section
backend/data/news_fetcher.py ~ import shared extractor, write to NewsArticle
backend/requirements.txt     + rapidfuzz, simhash, httpx, tenacity, python-dateutil,
                               scikit-learn, networkx, jugaad-data (optional, §4.7)
frontend/src/App.jsx         + /baskets, /news, /narratives routes
frontend/src/services/api.js + ~9 endpoints
frontend/src/components/layout/AppShell.jsx ~ nav (has uncommitted local edits)
frontend/src/pages/StockDetailPage.jsx      ~ Catalysts tab
frontend/src/pages/Dashboard.jsx            ~ basket-aware summary
vercel.json                                 + cron entries
docker-compose.yml                          + postgres service
```
</details>

---

## 18. Open decisions

Worth settling before M2, because each one changes the schema or the source list:

1. **Universe scope** — NSE/BSE only, or add US tickers? Note Finnhub's free tier is
   US-only, and Yahoo RSS is stale for many non-US symbols (already documented in
   `news_fetcher.py`). A mixed universe needs a second India-capable news source.
2. **Paid news API?** Free RSS caps coverage and freshness. NewsAPI / Marketaux / Alpha
   Vantage News would improve both at a monthly cost. Researched Sept 2026: Marketaux
   and NewsData.io both have usable free tiers for entity-tagged/global news, and
   Marketaux specifically ships pre-resolved ticker sentiment (§4.7) — worth prototyping
   as a free corroboration source before paying for anything. Alpha Vantage's news
   endpoint shares its ~25 req/day cap, so it's not viable as a primary feed regardless
   of budget.
3. **Per-user baskets or one global set?** Supabase Auth is already wired, so
   personalised baskets (risk profile, sector preferences, watchlist-constrained) are
   reachable — but they multiply the compute and the schema.
4. **Paper-trading mode?** Simulated positions per basket would make §11 and §12.7 far
   more convincing than snapshot-vs-benchmark maths.
5. **FinBERT or LLM-only for sentiment?** FinBERT is more consistent and free at
   inference; it costs ~2GB of image size and will not fit Render's free tier.
6. **Which signature features (§12) to commit to?** See the effort/payoff table in
   §12.8 — the recommendation is §12.2 + §12.3 + §12.1.
7. **Which free market-data API backs up yfinance/Finnhub?** Of the free options
   researched in §4.7, Twelve Data (~800 req/day) is the only one that explicitly lists
   NSE (`XNSE`) and BSE (`XBOM`) symbols, making it the natural second source for
   `price_fetcher.py`. `jugaad-data` covers the point-in-time bhavcopy need for §11.2
   separately. Re-verify both providers' limits at signup — free tiers change often.
