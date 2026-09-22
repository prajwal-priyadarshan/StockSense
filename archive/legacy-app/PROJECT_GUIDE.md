# StockSense-AI — Project Guide

A from-first-principles explanation of what this codebase actually does today,
how data moves through it, how the AI scoring works, how auth works, and
where the "multi-agent" question stands. This is deliberately **not** the
README (that's setup/run instructions) — this is the mental model.

Written against the code as of 2026-09-06. Two other docs are the source of
truth this guide leans on and you should treat as living documents:

- [`ENHANCEMENT_PLAN.md`](./ENHANCEMENT_PLAN.md) — the forward-looking build
  plan (news→baskets, entity linking, catalyst modelling). Large parts of
  Phase 1 and Phase 2 are already built (see §7 below); Phases 3+ are design,
  not code, as of this writing.
- `backend/routers/*.py` — the actual API surface, always more current than
  any prose description of it.

---

## 1. The one-paragraph version

StockSense-AI pulls price history, fundamentals, news, and Reddit chatter for
a tracked list of (currently NSE-listed) stocks, computes a handful of
technical indicators and a sentiment score, hands all of that as a text
prompt to an LLM (Groq-hosted, currently `openai/gpt-oss-120b`), and asks it
to return a **BUY / HOLD / SELL decision** plus three numeric scores
(`score_1d`, `score_1w`, `score_1m`, each an integer -5..+5). It stores that
in Postgres/SQLite and serves it over a FastAPI REST API to a React
dashboard. Separately, a newer pipeline crawls market-wide news (not just
per-ticker), deduplicates it, and links mentions to tickers via a
fuzzy-match + LLM cascade — this is infrastructure for a **future** "sort
stocks into baskets" feature that does not exist yet (see §8).

It is **not** a multi-agent system today (see §9) — it's a linear,
procedural pipeline with a single LLM call per unit of work.

---

## 2. Architecture at a glance

```mermaid
flowchart TB
    subgraph Sources["External data sources"]
        YF[yfinance<br/>price history]
        FH[Finnhub<br/>fundamentals + per-ticker news]
        RSS[RSS: Moneycontrol, ET,<br/>LiveMint, Business Standard, Hindu]
        NSE[NSE JSON APIs<br/>gainers/losers/52w/most-active]
        RD[Reddit search.json<br/>r/stocks, r/investing, r/wallstreetbets]
    end

    subgraph Backend["FastAPI backend (backend/)"]
        direction TB
        FETCH["data/*_fetcher.py, news_crawler.py,<br/>discovery_scraper.py, nse_client.py"]
        SIG["signals/aggregator.py<br/>build_signal_context() — RSI, MACD, BB, sentiment"]
        LINK["nlp/entity_linker.py<br/>alias-regex → rapidfuzz → Groq LLM"]
        AGENT["agent/prompt_builder.py + scorer.py<br/>Groq LLM call, or heuristic fallback"]
        DB[(Postgres / SQLite<br/>via SQLAlchemy + Alembic)]
        API["routers/*.py<br/>FastAPI REST endpoints"]
        AUTH["auth.py<br/>Supabase JWT verification"]
    end

    subgraph Frontend["React frontend (frontend/)"]
        UI["Dashboard, StockDetail, Prediction pages"]
        SB["Supabase JS client<br/>(sign-in, session token)"]
    end

    YF --> FETCH
    FH --> FETCH
    RSS --> FETCH
    NSE --> FETCH
    RD --> FETCH
    FETCH --> SIG
    FETCH --> LINK
    SIG --> AGENT
    LINK --> DB
    AGENT --> DB
    DB --> API
    AUTH --> API
    API <--> UI
    SB --> UI
```

Two pipelines run side by side, on different schedules, and **don't talk to
each other yet**:

1. **The scoring pipeline** (old, working, what actually drives the
   dashboard): per-ticker fetch → indicators → one LLM call → `DailyScore`.
2. **The news pipeline** (newer, Phase 1/2 of the enhancement plan): crawl
   many sources → dedupe → store `NewsArticle` rows → link mentions to
   tickers → `NewsMention`. Nothing downstream consumes `NewsMention` yet —
   there's no catalyst scoring or basket engine reading it (that's Phase 3/4,
   unbuilt). Today it's a growing, entity-linked news corpus and nothing
   more.

---

## 3. Tech stack

| Layer | Choice | Where |
|---|---|---|
| Backend framework | FastAPI (Python) | `backend/main.py` |
| ORM / migrations | SQLAlchemy + Alembic | `backend/models.py`, `backend/alembic/` |
| Database | SQLite by default locally; Postgres in Docker/Render/Supabase | `backend/database.py`, `docker-compose.yml` |
| LLM inference | Groq API (currently model `openai/gpt-oss-120b`, configurable via `LLM_MODEL`) | `backend/config.py:34`, `backend/agent/scorer.py` |
| Price data | `yfinance` | `backend/data/price_fetcher.py` |
| Fundamentals + per-ticker news | Finnhub API (fallback: Yahoo RSS) | `backend/data/fundamentals_fetcher.py`, `backend/data/news_fetcher.py` |
| Market-wide news crawl | `httpx` (async) + `feedparser` over RSS registry | `backend/data/news_crawler.py`, `backend/data/news_sources.py` |
| Article body extraction | `trafilatura`, BeautifulSoup fallback | `backend/data/extractor.py` |
| Dedup | URL normalization + SimHash near-duplicate detection | `backend/data/dedup.py` |
| Discovery scraping | NSE's own JSON screener endpoints via `httpx` | `backend/data/nse_client.py`, `backend/data/discovery_scraper.py` |
| Entity linking | Exact regex → `rapidfuzz` fuzzy → Groq LLM cascade | `backend/nlp/entity_linker.py` |
| Sentiment | VADER (`vaderSentiment`) over Reddit search results | `backend/data/sentiment_fetcher.py` |
| Technical indicators | Hand-rolled pandas (RSI, MACD histogram, Bollinger position) | `backend/signals/technical.py` |
| Scheduling | APScheduler (`BackgroundScheduler`, IST timezone) for long-lived processes; Vercel Cron (`GET` + `CRON_SECRET`) for serverless | `backend/pipeline/scheduler.py`, `backend/main.py:19`, `vercel.json` |
| Auth | Supabase Auth — JWT verified server-side (JWKS or HS256 secret) | `backend/auth.py` |
| Frontend framework | React 18 + Vite | `frontend/src/` |
| Routing | React Router | `frontend/src/App.jsx` |
| Styling | Tailwind CSS | `frontend/tailwind.config.js` |
| Charts | Recharts | `frontend/src/components/charts/StockPriceChart.jsx` |
| Animation | Framer Motion | throughout `frontend/src/components/landing/` |
| HTTP client | Axios, with an interceptor that attaches the Supabase bearer token | `frontend/src/services/api.js` |
| Deployment | Frontend → Vercel; Backend → Render or Docker; DB → Supabase Postgres | `DEPLOYMENT.md` |

---

## 4. How stock data actually gets in ("the web scraping")

There are **two very different kinds of scraping/fetching** in this project.
Don't conflate them — they answer different questions.

### 4.1 Per-ticker pull (drives the dashboard's AI score)

Triggered only when a ticker is being scored (`signals/aggregator.py:29`,
`build_signal_context`). For one ticker, it pulls, in parallel-ish
sequence:

- **Price history** — `yfinance` (`data/price_fetcher.py:12`), 3 months of
  daily OHLCV. This is not scraping in the HTML sense; it's Yahoo Finance's
  own (unofficial but widely used) data API via the `yfinance` package.
- **Fundamentals** — Finnhub's REST API (`data/fundamentals_fetcher.py`): PE
  ratio, EPS, revenue growth, 52-week range.
- **News** — Finnhub's company-news endpoint first
  (`data/finnhub_news.py`); if that's not configured or returns nothing,
  falls back to **scraping Yahoo Finance's per-ticker RSS feed**
  (`data/news_fetcher.py:19`) and extracting each article's body with
  `trafilatura` (`data/extractor.py`).
- **Sentiment** — hits Reddit's *public, unauthenticated* JSON search
  endpoint (`https://www.reddit.com/r/{subreddit}/search.json`) for the
  ticker name across `r/stocks`, `r/investing`, `r/wallstreetbets` by
  default, and runs VADER's `polarity_scores` over each post's
  title+selftext (`data/sentiment_fetcher.py:24`). This needs no Reddit API
  credentials — it's the same JSON any browser gets hitting that URL.

All of this is *pull*, on-demand, one ticker at a time. It answers "what's
the news/sentiment/technicals on TCS.NS right now?" — never "what's in the
news today, market-wide?".

### 4.2 Market-wide crawl (Phase 1 of the enhancement plan, built)

This is the newer, separate pipeline that answers the opposite question.
`pipeline/news_ingest.py` runs on a schedule (every 30 min during market
hours — `pipeline/scheduler.py:24`) and:

1. Walks a declarative source registry (`data/news_sources.py`) of RSS
   feeds — Moneycontrol, Economic Times Markets, LiveMint, Business
   Standard, The Hindu BusinessLine, plus Finnhub's general-news endpoint.
2. Fetches each source concurrently via `httpx.AsyncClient` with retry/backoff
   (`tenacity`) and **conditional GET** (stores `ETag`/`Last-Modified` per
   source in `SourceState` so a repeat poll is a cheap 304, not a full
   re-download).
3. Extracts each article's body the same way (`extractor.py`).
4. **Deduplicates** two ways (`data/dedup.py`): exact — normalized URL
   (`utm_*` stripped, trailing slash/AMP suffix removed) is `unique=True`
   in the DB; near-duplicate — SimHash of the title + first 500 chars, so
   the same wire story picked up by three outlets attaches as a
   `NewsArticleSource` row (raising `corroboration`) instead of inserting
   three separate `NewsArticle` rows.
5. Persists to `NewsArticle` with `source_tier` (1 = exchange/wire, 2 =
   major outlet, 3 = aggregator).

**Separately**, `pipeline/discovery_ingest.py` polls **NSE's own JSON
screener APIs** (`data/nse_client.py`) — the same endpoints
`nseindia.com`'s own site calls for its "Most Active", "Top Gainers/Losers",
and "52-Week High/Low" pages. This isn't article scraping; it's structured
JSON of *which tickers are moving right now*, stored as `DiscoverySignal`
rows. Any symbol found there that isn't already tracked gets on-ramped into
`stocks` with `is_active=False` — this is how the universe can grow beyond
the hardcoded 12 names without a code change.

`data/nse_client.py:36` is worth noting for anyone extending this: NSE's
JSON API 401s unless the client first loads the main HTML page to pick up
session cookies, so `_session()` does a throwaway `GET /` before hitting the
`/api/*` paths. This is public disclosure data (the same JSON the site's own
charts call), fetched with a plain GET — no auth bypass beyond what any
browser sends automatically.

**Scraping etiquette actually followed**: RSS/JSON APIs are preferred over
scraping rendered HTML everywhere; per-source rate limiting and
retry-with-backoff are in place; a dead source logs and is skipped rather
than raising into the pipeline (`ENHANCEMENT_PLAN.md §13.1` codifies this
as a rule, and the code follows it — see the `nse_client.NSEFetchError`
catch-and-skip pattern throughout).

### 4.3 Entity linking — turning "an article" into "this ticker"

Given a raw article, `nlp/entity_linker.py` decides which tracked
stock(s), if any, it's about, via a three-tier cascade (cheapest first):

1. **Exact alias match** — regex over title + first 1000 chars of body
   against a `TickerAlias` table (seeded in `data/ticker_registry.py`:
   "Tata Consultancy Services", "TCS", "Reliance Industries", "RIL", etc.).
   Confidence 0.95. Longest alias matches first so "HDFC Bank" claims its
   span before ambiguous "HDFC" can.
2. **Fuzzy match** — `rapidfuzz.process.extractOne` (threshold 88) over
   capitalized phrases pulled from the text, to catch spelling variants
   like "Larsen and Toubro" vs "Larsen & Toubro". Confidence 0.6–0.85.
3. **LLM disambiguation** — one Groq call, only fired when tiers 1–2 found
   nothing *or* hit an alias flagged `is_ambiguous` (e.g. "ITC", "SBI",
   "Reliance" — names that collide with a different company or a generic
   word). Returns strict JSON: which candidate tickers, confidence, and
   whether each is the article's *primary* subject vs. just mentioned in
   passing.

The **primary vs. mentioned** distinction (`NewsMention.is_primary`) is
explicitly called out in the code as load-bearing: an article about HDFC
Bank's results that quotes an ICICI analyst should only ever move HDFC, not
ICICI. There's also a hardcoded guard against a real false-positive class:
"Bank of India" (a real ticker) matching inside "Reserve Bank of India" (the
regulator) is discarded as an institutional-phrase false match
(`entity_linker.py:28`).

**What this feeds today: nothing downstream yet.** `NewsMention` rows exist
in the database and can be queried, but no scoring or basket logic reads
them. It's the foundation Phase 3 (catalyst modelling) needs, already laid.

---

## 5. How the AI scoring / "recommendation" actually works

This is the part that answers "how do we decide buy vs. sell" — and the
honest answer is: **there is no basket, portfolio, or multi-factor routing
system yet.** There's one LLM call per stock that returns one decision.

### 5.1 The pipeline (`pipeline/runner.py`)

For each active stock in `stocks` (or one ad-hoc ticker via `analyze_ticker`,
which auto-registers a ticker the user searched even if it's not in the
seeded 12):

1. `build_signal_context(ticker)` (`signals/aggregator.py:29`) assembles one
   flat dict: current price, 5-day % change, RSI(14), MACD histogram,
   Bollinger Band position (0=lower band, 1=upper band), volume ratio vs.
   20-day average, PE ratio, EPS, revenue growth YoY, 52-week high/low,
   the last 5 news headlines, and Reddit sentiment (compound score + post
   count).
2. `build_prompt(context)` (`agent/prompt_builder.py:4`) drops all of that
   into a fixed template addressed to "an expert portfolio manager with 20
   years of experience," and asks for 3–5 sentences of rationale followed by
   a strict tagged block:
   ```
   ===SCORES_START===
   score_1d: [integer -5..+5]
   score_1w: [integer -5..+5]
   score_1m: [integer -5..+5]
   decision: [BUY | HOLD | SELL]
   confidence: [LOW | MEDIUM | HIGH]
   ===SCORES_END===
   ```
3. `score_stock()` (`agent/scorer.py:51`) sends that to Groq
   (`client.chat.completions.create`, `temperature=0.2`), and
   `agent/parser.py` regex-extracts the tagged block into a dict.
4. **If `GROQ_API_KEY` is unset, or the Groq call throws for any reason**
   (bad key, decommissioned model, rate limit), it falls back to
   `_heuristic_score()` (`agent/scorer.py:14`) — a fully deterministic rule:
   RSI < 30 → +2, RSI > 70 → −2; Bollinger position < 0.2 → +1, > 0.8 → −1;
   Reddit sentiment > 0.2 → +1, < −0.2 → −1. Clamped to [-5, 5]; decision is
   BUY if ≥2, SELL if ≤−2, else HOLD; confidence is always LOW. **This
   fallback is a deliberate design principle repeated throughout the repo**:
   no external dependency should make the app fail outright, only degrade.
5. The result is persisted as one `DailyScore` row per (stock, date) —
   re-running the same day **replaces** rather than duplicates
   (`pipeline/runner.py:13`, `_save_score`) — plus a `SignalSnapshot` row
   holding the raw indicator values that produced it.

### 5.2 "Segregating stocks to buy" — what exists vs. what's planned

**What exists right now:** `GET /api/v1/recommendations/top-picks`
(`routers/recommendations.py:26`) takes every stock's most recent
`DailyScore`, sorts by `score_1m` descending, and returns the top N. That's
the entire "recommendation engine" today — one sort key, no grouping, no
weighting, no conviction, no risk labelling.

**What's planned but not built** (`ENHANCEMENT_PLAN.md` §6–§9, the
"catalyst model" and "basket engine"): classify each stock's *news-driven
catalysts* by event type (earnings beat, order win, regulatory probe, etc.),
give each event type a durability prior (how many days its effect
plausibly persists), decay that contribution with `exp(-age/durability)`,
and route each stock into one of several **baskets** —
`SHORT_TERM_MOMENTUM`, `SWING_EVENT`, `MEDIUM_TERM_TREND`,
`LONG_TERM_COMPOUNDER`, `HIGH_RISK_SPECULATIVE`, `AVOID_WATCH` — via gates
(liquidity floor, negative-catalyst exclusion), fit scores per horizon, and
a conviction score blending fit + LLM confidence + source corroboration +
cross-signal agreement. None of `baskets/`, `NewsAnalysis`,
`BasketSnapshot`, or `BasketHolding` exist in the codebase yet — they're
fully specified in the plan (schemas, routing formulas, API routes, even
frontend mockups) but zero lines of `baskets/*.py` have been written. If you
came here expecting to find a short/swing/medium/long-term basket UI, it
doesn't exist; the `score_1d/1w/1m` triad is the only horizon substrate in
place today, and it's populated by one undifferentiated LLM call, not by
the catalyst-durability model the plan describes.

---

## 6. Authentication — how users sign in and what's actually gated

**Provider:** Supabase Auth (hosted). The backend never issues its own
sessions — it only *verifies* tokens Supabase issued.

### 6.1 Backend verification (`backend/auth.py`)

- A request carries `Authorization: Bearer <supabase-access-token>`.
- `decode_token()` (`auth.py:71`) verifies it: if `SUPABASE_JWT_SECRET` is
  set (legacy Supabase projects), it's an HS256 shared-secret check; otherwise
  (current Supabase projects) it fetches the project's public JWKS
  (`https://<project>.supabase.co/auth/v1/.well-known/jwks.json`, cached via
  `PyJWKClient`) and verifies with ES256/RS256. **The two algorithm families
  are never mixed** — the code explicitly calls out why: accepting HS256
  when the intended scheme is asymmetric opens the classic
  algorithm-confusion attack where someone signs a forged token using the
  *public* key as if it were an HMAC secret.
- It also checks the `aud` claim equals `"authenticated"` (Supabase's
  service-role keys carry `"service_role"` instead, so this stops an admin
  key from being accepted as a normal user session) and validates `iss` and
  `exp`.
- `get_current_user` is a FastAPI dependency: if Supabase isn't configured
  at all (`SUPABASE_URL`/`SUPABASE_JWT_SECRET` both unset), it returns a
  synthetic `ANONYMOUS` user rather than failing — **auth degrades open by
  default**, matching the same "never make the app unusable without a key"
  philosophy as the Groq fallback. Set `AUTH_REQUIRED=true` to flip that to
  a hard 503 instead, which is what you'd do in a real deployment. There's
  also `get_optional_user` for endpoints that want to know who's asking
  without requiring it.

### 6.2 What's actually gated

The split is deliberate and documented in the router docstrings: **anything
that only reads the database is public; anything that spends LLM or
market-data quota requires sign-in.**

| Endpoint | Auth | Why |
|---|---|---|
| `GET /stocks/`, `GET /stocks/latest/{symbol}`, `GET /stocks/prices/{symbol}`, `GET /recommendations/top-picks`, `GET /scores/*` | Public | Reads from DB only |
| `GET /stocks/analyze/{symbol}` | **Required** (`get_current_user`) | Live yfinance + news + sentiment + Groq call, on demand |
| `POST /pipeline/run` | **Required** | One Groq call per active ticker — the most expensive endpoint in the app |
| `POST /pipeline/ingest-news`, `/ingest-discovery`, `/link-entities`, `/ingest-universe` | **Required** | Burns each source's rate limit / a Groq call per ambiguous article |
| `GET /pipeline/run` and friends (same paths, GET) | `CRON_SECRET` bearer token, not user auth | The Vercel Cron entrypoint — serverless has no in-process scheduler (see §7), so these GETs are the only thing that keeps the nightly jobs running once deployed there |

### 6.3 Frontend (`frontend/src/context/AuthContext.jsx`, `services/api.js`)

- Uses `@supabase/supabase-js` directly in the browser for email/password
  sign-in/sign-up and Google OAuth (`signInWithOAuth({provider: 'google'})`).
- Axios's request interceptor (`services/api.js:18`) reads the current
  Supabase session on *every* request and attaches
  `Authorization: Bearer <token>` — harmless on public endpoints, required
  on gated ones. Tokens are read live from Supabase (which auto-refreshes),
  never cached in component state, so an expired token doesn't get
  silently reused.
- **Demo mode**: if `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY` aren't set
  in the frontend `.env`, `AuthContext` falls back to a **fully local mock
  auth system** — sign-up/sign-in against `localStorage`-backed fake
  accounts, a fake JWT string (`'mock-jwt-token'`) that the backend would
  never actually accept. This exists purely so the UI is fully clickable for
  a visitor/reviewer with zero backend or Supabase setup; it does not
  provide real access to gated backend endpoints (a real backend would
  reject the mock token, but public endpoints work fine either way, and
  `routers/demo.py`'s `GET /demo/analyze/{symbol}` gives the frontend a
  canned analysis to render when the live backend is unreachable at all).

---

## 7. Orchestration & scheduling

Two completely different scheduling mechanisms exist because the backend
targets two deployment shapes:

- **Long-lived process** (Docker, Render): `pipeline/scheduler.py` starts an
  in-process `APScheduler` `BackgroundScheduler` (Asia/Kolkata timezone) with
  cron-style jobs: `run_pipeline` nightly at 20:30 IST, `ingest_news` +
  `ingest_discovery_signals` every 30 min during 08:00–20:00 IST on
  weekdays, `link_pending_articles` 5 minutes after each news ingest (so
  fresh articles are waiting for it), and `ingest_expanded_universe` daily
  at 06:00 IST. Every job sets `coalesce=True, max_instances=1` so a slow
  run never stacks with the next tick.
- **Serverless** (Vercel): `main.py:19` detects `VERCEL` in the environment
  and skips starting APScheduler entirely (a background thread doesn't
  survive across Vercel's short-lived function invocations). Instead,
  `vercel.json`'s cron entries hit the `GET` variants of the same pipeline
  endpoints, authenticated by `CRON_SECRET` instead of a user token.

Both paths call the exact same underlying functions
(`run_pipeline`, `ingest_news`, etc.) — the scheduling mechanism is the only
thing that differs.

---

## 8. Database schema — what's live vs. what's aspirational

`backend/models.py` currently defines (Postgres in prod via Alembic
migrations, SQLite locally via `Base.metadata.create_all()` on startup —
see `main.py:42`):

**Core scoring (original, actively used):**
- `Stock` — ticker, name, exchange, sector, `is_active`
- `DailyScore` — one row per (stock, date): `score_1d/1w/1m`, `decision`,
  `confidence`, `rationale`, raw LLM response
- `SignalSnapshot` — the indicator values behind one `DailyScore` (RSI,
  MACD, BB position, sentiment, PE, EPS, price, volume ratio)
- `NewsArticle` — per-ticker news; originally a **dead table** (only ever
  read, never written — `ENHANCEMENT_PLAN.md` flagged this as gap 1.2.2)

**News pipeline (Phase 1/2, built and actively written to):**
- `NewsArticleSource` — corroboration join (one row per distinct outlet
  carrying a deduped story)
- `SourceState` — per-source ETag/Last-Modified/failure-count bookkeeping
  for conditional GET
- `DiscoverySignal` — one row per (symbol, gainers/losers/52w/most-active)
  hit from the NSE screener scrape
- `TickerAlias` — name variants an entity-linker match can resolve to a
  `Stock` (`is_ambiguous` flags names like "ITC"/"SBI"/"Reliance" that must
  always escalate to LLM disambiguation)
- `NewsMention` — one (article, stock) link with confidence, `is_primary`,
  and which tier resolved it (`exact`/`fuzzy`/`llm`) — currently a leaf
  table nothing downstream reads yet

**Not yet modeled at all** (planned in `ENHANCEMENT_PLAN.md` §6–§8, zero
code exists): `NewsAnalysis` (event type, direction, magnitude, durability),
`Basket`, `BasketSnapshot`, `BasketHolding`, `BasketPerformance`,
`PipelineRun` (a run-history/observability table).

---

## 9. Is this a multi-agent system? (No — here's what it actually is, and how to get there)

**No.** Despite the directory being named `backend/agent/`, there is no
autonomous agent here in the sense of "an LLM that plans, calls tools, and
iterates." What exists is:

- A **fixed, single-shot prompt** per stock (`prompt_builder.py`) built from
  pre-computed data the *Python code* fetched — the LLM never decides what
  data to look at, never calls a tool, never sees intermediate results and
  changes course. It's one text-completion call, `temperature=0.2`, that
  returns rationale + a fixed-format score block.
- The "three-tier cascade" in `entity_linker.py` looks agent-like (it
  escalates from cheap to expensive) but it's a deterministic if/elif
  cascade written in Python, not an LLM choosing which tier to use.
- There is exactly **one LLM call per unit of work** (per ticker for
  scoring, per ambiguous article for entity linking) — no LLM-to-LLM
  handoff, no debate, no critique-and-revise loop, no shared scratchpad
  between calls.

So: it's a **linear data pipeline with LLM calls at two fixed points**, not
a multi-agent system. That's a legitimate and often-correct architecture —
it's cheap, deterministic to reason about, and every LLM call already has a
non-LLM fallback (§5.1, §4.3) — but it's worth being precise about the
distinction if the goal is to actually build toward one.

### 9.1 How you'd extend this toward a real multi-agent system

The enhancement plan's own stage boundaries (§2's 7-stage pipeline) are
already a natural decomposition into specialist agents — that architecture
was designed stage-by-stage precisely so each stage *could* become an
independent actor later. Concretely, a multi-agent version of this project
would look like:

1. **Give each specialist its own agent instead of a shared prompt
   template.** Today one prompt crams technicals + fundamentals + news +
   sentiment into a single call. Split into:
   - A **Technical Analyst** agent (reads price/volume, reasons about
     momentum/mean-reversion)
   - A **Fundamentals Analyst** agent (reads PE/EPS/growth, reasons about
     valuation)
   - A **News/Catalyst Analyst** agent (this is exactly `agent/news_analyst.py`
     from `ENHANCEMENT_PLAN.md` §6.2 — event type, direction, durability)
   - A **Sentiment/Divergence Analyst** agent (reads Reddit vs. press —
     `ENHANCEMENT_PLAN.md` §12.3's "Divergence Radar" is already scoped as
     exactly this)
   - A **Bear-Case / Red Team** agent that's explicitly prompted to argue
     *against* the thesis the others built (§12.5 in the plan) — this is the
     single highest-value addition for making the system's output
     trustworthy rather than just optimistic.
   - A **Portfolio Manager / Router** agent that takes all of the above and
     makes the final basket-assignment call — this is the natural home for
     the routing logic in `ENHANCEMENT_PLAN.md` §7.2, done by an LLM
     weighing conflicting analyst opinions instead of a fixed formula.
2. **Let agents call tools instead of being handed a pre-built context
   dict.** Right now `build_signal_context()` decides in Python what data
   the LLM sees. A true agent loop (e.g. via the Claude Agent SDK, or Groq's
   tool-calling support) would give the LLM `fetch_price_history(ticker)`,
   `fetch_news(ticker)`, `fetch_fundamentals(ticker)` as callable tools and
   let it decide what it needs and iterate — more expensive, but able to
   follow up ("this PE looks stale, let me check EPS trend before I trust
   it") in a way a fixed template can't.
3. **Add inter-agent communication for genuine multi-agent behavior**, not
   just parallel independent calls. A design worth considering:
   analysts write structured findings to a shared blackboard (a DB table or
   in-memory object per run), the Bear-Case agent reads all of them and
   produces counter-arguments, and the Portfolio Manager agent sees both the
   bull case and the bear case before deciding — this is where "multi-agent"
   stops being marketing and starts being architecturally real (agents
   whose output changes based on what other agents concluded).
4. **Orchestration options**, roughly cheapest-to-adopt first given this is
   already a Python/FastAPI codebase:
   - Keep it hand-rolled: a `pipeline/agents/orchestrator.py` that calls
     each specialist function in sequence/parallel (via `asyncio.gather`)
     and passes results forward — no new dependency, matches the existing
     style exactly.
   - Adopt a framework once the hand-rolled version's coordination logic
     gets unwieldy: LangGraph (explicit state-machine graphs, good fit for
     the gate→fit→conviction pipeline in `ENHANCEMENT_PLAN.md` §7.2),
     CrewAI (role-based agents with a manager, closest conceptual match to
     "Technical Analyst / Fundamentals Analyst / Portfolio Manager"), or
     AutoGen (best if you want agents to literally converse in a chat loop —
     the closest match for a "bull case vs. bear case" debate).
   - If staying inside Anthropic's tooling: the **Claude Agent SDK** gives
     you the tool-calling loop from point 2 directly, and Claude Code's own
     `Agent`/subagent pattern (what dispatches the `Explore`, `Plan`, and
     `general-purpose` agents you can see in this very session) is a
     working reference implementation of "one orchestrator, several
     narrowly-scoped subagents, each with its own toolset" worth studying
     even if you don't use the SDK directly.
5. **Cost discipline carries over.** Whatever you build, keep the two
   principles already established in this codebase: **every LLM call needs
   a deterministic non-LLM fallback** (so the system degrades, never
   breaks, when a key is missing or a model is decommissioned — exactly
   what `_heuristic_score()` and the entity-linker's exact/fuzzy tiers
   already do), and **batch aggressively** (the plan's own §6.2 batches 5–10
   articles per catalyst-analysis call for this reason). A 5-agent
   architecture that calls Groq 5x more often per stock than today needs
   that discipline even more than the current single-call design does.

---

## 10. Frontend structure

| Page | Route | Auth | What it shows |
|---|---|---|---|
| `Home.jsx` | `/` | Public | Landing page — pitch, feature grid, pricing, FAQ |
| `SignIn.jsx` | `/signin`, `/signup` | Public | Supabase (or demo-mode mock) auth forms |
| `Dashboard.jsx` | `/dashboard` | **Protected** | Top picks (`TopPicks.jsx`, from `/recommendations/top-picks`), stock cards |
| `StockDetailPage.jsx` | `/stock/:symbol` | **Protected** | Price chart (Recharts), full AI analysis for one ticker |
| `Prediction.jsx` | `/predict` | **Protected** | AI-powered prediction view |

`ProtectedRoute.jsx` gates the three authenticated pages client-side (in
addition to the backend's own auth checks on the expensive endpoints —
defense in depth, not the only line of protection). `services/api.js` is
the single Axios instance every page calls through; it's also where you'd
add the `getBaskets`/`getNews`/`getNarratives` calls `ENHANCEMENT_PLAN.md`
§9.3 specifies once those backend routes exist.

---

## 11. Known gaps and deliberately-deferred work

Worth knowing before you assume something is "missing" vs. "not started":

- **`bse_announcements`, `moneycontrol_top_gainers`, `screener_in_screens`,
  `trendlyne_analyst_ratings`** are registered as sources but marked
  `implemented=False` — they give company *names*, not tickers, and wiring
  them up cleanly wants the entity linker (which now exists) properly
  integrated into the discovery path. Not done yet.
- **§5.1's "full NSE+BSE equity list"** was substituted with NSE Indices
  Ltd's Nifty 500 CSV, because NSE's own bulk equity CSV endpoint 404s as of
  Sept 2026 (path drift). BSE's equivalent list was skipped for the same
  "unverified endpoint shape" reason.
- **Entity-linking validation** (`scripts/validate_entity_linking.py`) runs
  against a 50-example *synthetic* gold set the developer authored, not the
  200 hand-labeled real articles the plan calls for. Treat the reported
  0.98 precision as encouraging, not proven.
- **Phases 3–8 of `ENHANCEMENT_PLAN.md`** (catalyst modelling, the basket
  engine, basket API routes, basket frontend, performance tracking,
  backtesting) and **all of §12's signature features** (narrative threads,
  the catalyst half-life clock, divergence radar, self-calibrating
  durability) are fully specified in the plan but **zero code exists** for
  any of them.

---

## 12. Quick file-to-concept index

| Concept | File |
|---|---|
| Where a request enters | `backend/main.py` |
| API route tree | `backend/routers/api.py` |
| Which endpoints require sign-in | grep `get_current_user` across `backend/routers/` |
| JWT verification logic | `backend/auth.py` |
| Settings / env vars | `backend/config.py` |
| DB tables | `backend/models.py` |
| Migrations | `backend/alembic/versions/` |
| Per-ticker data assembly | `backend/signals/aggregator.py` |
| The LLM prompt | `backend/agent/prompt_builder.py` |
| The LLM call + fallback | `backend/agent/scorer.py` |
| Parsing the LLM's response | `backend/agent/parser.py` |
| Nightly/on-demand scoring | `backend/pipeline/runner.py` |
| Scheduling (both modes) | `backend/pipeline/scheduler.py`, `vercel.json` |
| Market-wide news crawl | `backend/pipeline/news_ingest.py`, `backend/data/news_crawler.py` |
| News source registry | `backend/data/news_sources.py` |
| Dedup logic | `backend/data/dedup.py` |
| NSE screener scraping | `backend/data/nse_client.py`, `backend/data/discovery_scraper.py` |
| News → ticker linking | `backend/nlp/entity_linker.py` |
| React routes | `frontend/src/App.jsx` |
| Frontend API client | `frontend/src/services/api.js` |
| Frontend auth state | `frontend/src/context/AuthContext.jsx` |
| The full future roadmap | `ENHANCEMENT_PLAN.md` |

---

*Generated as a working reference, not a promise about future behavior —
re-verify against the code (line numbers especially) before relying on any
specific claim here for a decision that matters.*
