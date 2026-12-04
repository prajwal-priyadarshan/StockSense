# StockSense: Multi-Agent Stock Analysis Platform, Build Plan

| Field | Value |
|---|---|
| What this is | The single plan for finishing StockSense as a **multi-agent stock analysis platform for NSE stocks** |
| Replaces | `docs/CAPSTONE-AUDIT-AND-PLAN.md` (the earlier draft, which narrowed the project too far) and, once accepted, `REMAINING-WORK.md` |
| Written | 3 December 2026, from an audit of branch `feat/remaining-work` |
| Changes made so far | None. Every deletion and edit below is an instruction for you (or me, once you say go) |
| How to use it | Read sections 1 to 3 to understand the product. Do section 6 (cleanup) first, then build phase by phase from section 8. Tick boxes as you go |

---

## Contents

1. [The product in one page](#1-the-product-in-one-page)
2. [Decisions this plan makes](#2-decisions-this-plan-makes)
3. [How the finished platform works](#3-how-the-finished-platform-works)
4. [Where every part stands today](#4-where-every-part-stands-today)
5. [Files the platform needs](#5-files-the-platform-needs)
6. [Cleanup: files to delete and how](#6-cleanup-files-to-delete-and-how)
7. [Bugs to fix before building](#7-bugs-to-fix-before-building)
8. [Build plan, phase by phase](#8-build-plan-phase-by-phase)
9. [Quality bar for a good end product](#9-quality-bar-for-a-good-end-product)
10. [Research angle for the capstone](#10-research-angle-for-the-capstone)
11. [Risks](#11-risks)
12. [Open decisions](#12-open-decisions)
13. [Appendix: facts from the audit](#13-appendix-facts-from-the-audit)

---

## 1. The product in one page

**StockSense is a team of AI analyst agents that study an NSE stock from different angles, argue about it, and give
you one calibrated, sourced view.**

You type "analyse TCS" (or open its page). Six specialist agents work on it at the same time:

| Agent | Looks at | Uses an LLM? |
|---|---|:-:|
| Technical Analyst | Price trend, breakouts, gaps, volume | No |
| Quant Analyst | Volatility, likely price range | No |
| Regime Analyst | Is the market calm, trending or stressed | No (optional short LLM note) |
| News & Filings Analyst | Company announcements and news, with exact quotes | Yes, to extract events |
| Fundamental Analyst | Quarterly results: revenue, profit, margins, growth | Code computes; LLM explains |
| Flow Analyst | Bulk and block deals, institutional buying and selling | No |

Then:

- the **Skeptic** attacks their findings (stale data, thin history, one source only, agents contradicting each other);
- the **Belief Engine** combines what survives into three probabilities (big move up, no big move, big move down),
  giving more weight to agents whose past calls were right;
- the **Narrator** writes a report where every number and claim links to its source;
- weeks later the **Auditor** checks what actually happened and updates how much each agent is trusted.

Around that core: a dashboard of all stocks, a stock page showing each agent's view, chat, alerts when the team changes
its mind, and a track-record page showing how reliable each agent has been.

**What makes it different from other "AI stock analyst" projects**

1. Agents produce *evidence*, never probabilities. Code turns evidence into numbers, so nothing is made up.
2. Every claim from text is checked against a word-for-word quote in the source.
3. A dedicated Skeptic agent challenges the others before anything is shown.
4. Each agent earns or loses trust from its scored track record.
5. It says "no clear view" when the agents have nothing reliable, and explains why.

**What it is not:** a trading bot, a buy/sell tip service, or a high-frequency system. It places no orders.

---

## 2. Decisions this plan makes

These are my calls, based on your message and the code. Change any of them and I will update the plan.

| # | Decision | Reason |
|:-:|---|---|
| D-A | **Single user** (you). Login and the account code stay, but run as one workspace | It already works and is tested; removing it is a big refactor with no benefit |
| D-B | **Trading is removed** (orders, risk limits, broker execution, kill switch, approvals) | It never fired, it is not analysis, and it adds regulatory risk |
| D-C | **Keep the event bus (Redpanda), Redis and Temporal** | They are the backbone of a multi-agent system: agents publish evidence on the bus, and Temporal runs the multi-agent analysis durably, in parallel, with progress |
| D-D | **Keep live prices** (tick ingest, stream engine, push) | A live dashboard makes the product feel real; the intraday technical agent feeds from it |
| D-E | **Agents are plain Python classes behind one contract**, not a framework like LangChain or CrewAI | The existing code is hand-written and tested; one contract keeps each agent replaceable and testable |
| D-F | **Free services only**: Angel One (data), Groq free tier (LLM), public RSS feeds | Your budget rule |
| D-G | **Universe: Nifty 50 first**, Nifty 100 once the pipeline is stable | Keeps LLM volume inside the free tier |
| D-H | Remove the observability containers (Prometheus, Grafana, OTel) from the default start | They generate most of the 11 GB of log spam and nobody reads them; keep the config files for later |

---

## 3. How the finished platform works

### 3.1 Architecture

```mermaid
flowchart TB
    classDef agent fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef core fill:#166534,stroke:#14532d,color:#ffffff
    classDef edge fill:#b45309,stroke:#78350f,color:#ffffff
    classDef store fill:#075985,stroke:#0c4a6e,color:#ffffff
    classDef src fill:#334155,stroke:#0f172a,color:#ffffff

    subgraph SOURCES["Data sources, free"]
        ANG["Angel One<br/>prices, live ticks"]:::src
        ANN["BSE announcements RSS<br/>news RSS"]:::src
        RES["Quarterly results"]:::src
        DEAL["Bulk and block deals<br/>FII and DII flows"]:::src
    end

    subgraph SCOUTS["Scouts: fetch and store raw data"]
        PS["Price scout"]
        NS["News and filings scout"]
        FS["Fundamentals scout"]
        FLS["Flow scout"]
        TI["Tick ingest, stream engine"]
    end

    subgraph AGENTS["Analyst agents: data to evidence"]
        TA["Technical"]:::agent
        QA["Quant"]:::agent
        RA["Regime"]:::agent
        NA["News and Filings"]:::agent
        FA["Fundamental"]:::agent
        FLA["Flow"]:::agent
    end

    subgraph REVIEW["Review and decision"]
        SK["Skeptic agent"]:::agent
        BE["Belief engine<br/>combines evidence, trust weights"]:::core
        NR["Narrator agent"]:::agent
        AU["Auditor<br/>scores outcomes, updates trust"]:::core
    end

    subgraph ORCH["Orchestration"]
        COND["Conductor<br/>routes questions"]:::agent
        WF["Temporal workflows<br/>daily run, deep analysis"]:::core
    end

    subgraph WATCH["Watchers"]
        SEN["Sentinel: alerts"]:::core
        RK["Ranking: screener lists"]:::core
    end

    BUS[("Event bus<br/>evidence.created, belief.updated")]:::store
    PG[("Postgres, TimescaleDB<br/>bars, documents, evidence, beliefs, reports")]:::store
    RD[("Redis<br/>live quotes, hot beliefs")]:::store
    LLM["Groq LLM"]:::src

    API["API gateway<br/>REST and streaming"]:::edge
    PUSH["Push gateway<br/>live quotes"]:::edge
    WEB["React web app"]:::edge

    ANG --> PS
    ANG --> TI
    ANN --> NS
    RES --> FS
    DEAL --> FLS
    PS --> PG
    NS --> PG
    FS --> PG
    FLS --> PG
    TI --> RD

    WF --> TA & QA & RA & NA & FA & FLA
    TA & QA & RA & NA & FA & FLA --> BUS
    BUS --> SK --> BE
    BE --> BUS
    BE --> PG
    BE --> RD
    BUS --> SEN
    BUS --> RK
    AU --> BE
    NA <--> LLM
    FA <--> LLM
    NR <--> LLM
    SK <--> LLM

    WEB <--> API
    WEB <--> PUSH
    PUSH <--> RD
    API --> COND --> WF
    API --> PG
    NR --> API
```

### 3.2 The agent contract

Every analyst agent implements the same small interface. This is what makes the system genuinely multi-agent rather
than one script: agents are independent, swappable, run in parallel, and are judged separately.

```mermaid
classDiagram
    class AnalysisContext {
        symbol
        as_of_date
        snapshot_id
        horizons
        data_ports
        llm_gateway_or_none
    }
    class AgentReport {
        agent_name
        symbol
        as_of_date
        status: ok / no_data / failed
        stance: positive / neutral / negative
        evidence: list of EvidenceItem
        summary: short text
        data_age
        llm_calls_and_cost
    }
    class EvidenceItem {
        evidence_key
        direction
        strength: weak / strong
        half_life_sessions
        known_time
        sources: list of SourceRef
    }
    class SourceRef {
        kind: bar / document / result / deal
        ref_id
        quote_or_value
        url
    }
    class Analyst {
        <<interface>>
        name
        source
        analyse(AnalysisContext) AgentReport
    }
    Analyst ..> AnalysisContext
    Analyst ..> AgentReport
    AgentReport *-- EvidenceItem
    EvidenceItem *-- SourceRef
```

Rules every agent obeys:

1. **No probabilities from agents.** An agent emits evidence keys; the belief engine looks up how often that evidence
   was followed by each outcome (a likelihood ratio fitted from history).
2. **Point in time.** An agent may read only data known before `as_of_date`'s close.
3. **Every evidence item has at least one source reference.** Text evidence must carry a verbatim quote.
4. **Failure is a status, not a crash.** If the news feed is down, the News agent returns `no_data` and the others
   still run. The report shows which agents were missing.
5. **Agents only read.** They call the read-only tools in `packages/tools`; none can write elsewhere or place orders.

### 3.3 Deep analysis: what happens when you click "Analyse"

```mermaid
sequenceDiagram
    actor U as You
    participant W as Web app
    participant G as API gateway
    participant T as Temporal: DeepAnalysisWorkflow
    participant A as Six analyst agents
    participant S as Skeptic
    participant B as Belief engine
    participant N as Narrator
    participant D as Database

    U->>W: Analyse TCS
    W->>G: POST /v1/analysis/TCS
    G->>T: start, or return cached run for this snapshot
    G-->>W: run id
    W->>G: GET /v1/analysis/runs/{id}/stream
    T->>T: 1 pin snapshot
    T->>T: 2 refresh inputs if stale
    par 3 run analysts in parallel
        T->>A: technical, quant, regime
        T->>A: news and filings, fundamental, flow
    end
    A-->>T: six AgentReports
    G-->>W: progress per agent, live
    T->>S: 4 skeptic review, code checks plus LLM critique
    S-->>T: challenges
    T->>B: 5 combine evidence with trust weights
    B-->>T: probabilities, range, drivers, no-edge reasons
    T->>N: 6 write report, every number checked
    N-->>T: report with citations
    T->>D: 7 save run, agent reports, report
    G-->>W: done
    W-->>U: report, agent panel, skeptic panel, sources
```

### 3.4 The daily run: keeps everything fresh without you

```mermaid
flowchart TB
    A["16:00 IST on trading days, catch-up if the laptop was asleep"] --> B["Refresh daily bars"]
    B --> C["Fetch new announcements, news, results, deals"]
    C --> D["Run the six analyst agents for every stock in the universe"]
    D --> E["Skeptic checks"]
    E --> F["Belief engine: probabilities per stock and horizon"]
    F --> G["Score forecasts that matured today"]
    G --> H["Update each agent's trust weight from its track record"]
    H --> I["Sentinel alerts and screener lists"]
    I --> J["Write daily report and pipeline status"]
```

During market hours, the live path keeps quotes moving and the intraday Technical agent adds evidence as it appears.

### 3.5 The trust loop: why agents improve over time

```mermaid
flowchart LR
    E["Agent evidence"] --> B["Belief"]
    B --> F["Forecast stored"]
    F --> O["Horizon passes, real outcome known"]
    O --> S["Score: did the belief get better or worse because of this agent?"]
    S --> W["Agent trust weight"]
    W --> B
```

This already exists for the Technical and Quant sources (`packages/belief/reliability.py`). Phase 3 extends it to every
agent, so the track-record page can show, for example, "News agent: helped on 1-day forecasts, no measurable help at 20
days".

### 3.6 Screens

```mermaid
flowchart LR
    L["Landing"] --> LG["Sign in"]
    LG --> DB["Dashboard<br/>all stocks, agent consensus, live prices"]
    DB --> SP["Stock page<br/>probabilities, agent panel, evidence"]
    SP --> AN["Analysis report<br/>streamed agent progress, skeptic, citations"]
    DB --> CH["Ask<br/>chat with citations"]
    DB --> AL["Alerts"]
    DB --> TR["Track record<br/>per-agent trust, calibration"]
    SP --> CH
```

| Screen | Must show |
|---|---|
| Dashboard | Every stock in the universe (never an empty table), live price and day change, one dot per agent coloured by stance, overall probabilities, "no clear view" with its reason, screener lists |
| Stock page | Price chart with forecast range, three probabilities per horizon, the **agent panel** (one card per agent: stance, top evidence, data age, trust), the **Skeptic panel**, evidence list with a drawer showing the quote and source link |
| Analysis report | Live progress for each agent while running, then the narrator's report with numbered citations, agent cards, skeptic challenges, cost and snapshot time |
| Ask | Chat answers with citations; routes to the right agent data |
| Alerts | Rules ("tell me when de-rating on any watchlist stock goes above 40 percent"), alert list with what caused it |
| Track record | Per-agent trust over time, calibration charts (reliability diagram), scores against simple baselines |

### 3.7 API after the build

| Method and path | Purpose | Exists today |
|---|---|:-:|
| `POST /v1/auth/login` | Sign in | Yes |
| `GET /v1/dashboard` | Universe with prices, beliefs, agent stances | Partly (watchlist only, change hard-coded to 0) |
| `GET /v1/stocks/{symbol}` | Stock detail | Yes (404s without a live quote) |
| `GET /v1/stocks/{symbol}/agents` | Latest report from each agent | **New** |
| `GET /v1/stocks/{symbol}/evidence`, `GET /v1/evidence/{id}` | Evidence and source | Yes |
| `GET /v1/stocks/{symbol}/forecasts` | Past forecasts and outcomes | Yes |
| `POST /v1/analysis/{symbol}` | Start deep analysis | Partly (`POST /v1/analysis?symbol=`) |
| `GET /v1/analysis/runs/{id}` and `/stream` | Report and live progress | Partly |
| `GET /v1/agents` | Agent roster with trust and status | **New** |
| `GET /v1/screener`, `/v1/screener/lists/{name}` | Screener | Yes |
| `POST /v1/chat/sessions`, `.../messages` | Chat | Yes |
| `GET|POST|PATCH|DELETE /v1/alerts/rules`, `GET /v1/alerts` | Alerts | Yes |
| `GET /v1/calibration`, `/v1/reliability` | Track record | Yes |
| `GET|PUT /v1/watchlist` | Watchlist | Yes |
| `GET /v1/system/status` | Feed, last daily run, data age | Partly (no data age) |

Removed: `/v1/proposals*`, `/v1/orders*`, `/v1/portfolio`, `/v1/killswitch`.

---

## 4. Where every part stands today

Legend: **Keep** works as needed. **Finish** exists but must be completed or connected. **New** must be built.
**Delete** remove (section 6).

### 4.1 Agents

| Agent | Today | Verdict | What is left |
|---|---|:-:|---|
| Conductor | Rule-based routing for chat, clarifying questions, refuses buy/sell advice | Finish | Route "analyse X" to deep analysis; LLM fallback for unclear questions |
| Technical Analyst | Daily price events feed beliefs (`belief/evidence.py`); intraday service `services/technical_analyst` runs but its evidence has no effect (no fitted ratios) | Finish | Wrap both behind the agent contract; fit ratios for intraday keys once enough sessions are recorded, otherwise show them as context only |
| Quant Analyst | Volatility forecasts and ranges work (`packages/quant`) | Finish | Wrap behind the contract; add skew and range-change evidence |
| Regime Analyst | HMM model exists in `quant/regime.py` but nothing uses it; UI shows "not computed yet" | Finish | Fit on Nifty index returns daily, emit `regime.*` evidence, show regime chip |
| News & Filings Analyst | Extraction with quote check exists (`agents/event_analyst.py`, precision 0.96 on 31 synthetic documents); news scout exists with no feed; 0 documents stored | Finish (largest job) | Configure feeds, add filings source, connect extraction to evidence and beliefs, real document test set |
| Fundamental Analyst | Does not exist | New | Results data source, ratio code, evidence types, LLM explanation |
| Flow Analyst | Does not exist | New | Deals and flow data source, evidence types |
| Skeptic | 5 code checks run; sensitivity check runs; LLM critique (`skeptic_llm.py`) built but unused | Finish | Add single-source and agent-disagreement checks; wire LLM critique into reports |
| Belief Engine | Works (`packages/belief`, `services/belief_engine`) | Keep | Extend sources to all agents |
| Narrator | Works in chat with number and citation checks | Keep | Use for deep analysis reports with citations |
| Auditor | Scores forecasts, fits trust weights for two sources | Finish | Trust per agent, per horizon |
| Sentinel | Alert rules on belief changes, running service | Keep | Remove the "holdings" scope (needs trading) |
| Ranking | Screener lists, running service | Keep | Add "agents disagree" list |

### 4.2 Platform

| Part | Verdict | Note |
|---|:-:|---|
| Price scout, tick ingest, stream engine, push | Keep | Fix the bugs in section 7 |
| News scout | Finish | Becomes "news and filings scout" |
| API gateway | Finish | Remove trading, add agent endpoints, fix day change and 404 |
| Temporal workflows | Finish | Deep analysis grows from 3 to 7 stages; trading workflow deleted |
| Tenancy, accounts, security, quotas | Keep as is | Single workspace; quotas protect the free LLM budget |
| Tools package | Finish | Already built, used by nothing; agents will call it. Remove `get_holdings` |
| LLM client | Keep | Budgets, caching, recording, replay |
| Trading (package, routes, workflow, jobs, scripts, pages) | Delete | Section 6 |
| Sample service, dev dashboard | Delete | Scaffolding |
| Frontend pages Dashboard, Stock, Chat, Alerts, Calibration | Finish | Agent panel, never-empty dashboard, report page |
| Frontend Trading and Settings pages | Delete | |

---

## 5. Files the platform needs

This is the complete map of what stays and what each part is for. Paths are relative to the repository root.
Test folders (`tests/`) belong to the component above them and stay with it.

### 5.1 Root

| Path | Purpose | Action |
|---|---|---|
| `README.md` | Project overview | Rewrite to match this plan (phase 6) |
| `RUNNING.md` | How to start and stop | Update after cleanup |
| `Makefile` | Commands | Remove targets for deleted scripts |
| `.env.example` | Settings template | Remove trading and Kite-order settings |
| `CLAUDE.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md` | Repository rules and history | Keep |
| `.gitignore`, `.dockerignore`, `.pre-commit-config.yaml` | Tooling | Keep |
| `.github/workflows/ci.yml`, `migrations.yml`, `evals.yml` | CI | Keep |

### 5.2 Backend shared packages (`backend/packages/`)

| Package | Purpose in the platform | Action |
|---|---|---|
| `agents` | All agents: conductor, event analyst, skeptic, LLM skeptic, narrator, quotes and number checks, facts, evals | Keep; delete `proposal_sanity.py`; add analyst modules (5.6) |
| `belief` | Evidence types, likelihood ratios, belief update, trust weights, tempering, no-edge rules, challenges | Keep; extend evidence types |
| `quant` | Features, volatility, baselines, scenarios, scoring, walk-forward, regime model | Keep |
| `llm_client` | One gateway to the LLM: budget, cache, redaction, recording | Keep |
| `documents` | Document chunking, tagging, hashing, embedding, story clustering | Keep; wire clustering in |
| `tools` | Read-only tools agents may call | Keep; remove `get_holdings` |
| `data_access` | Database and Redis repositories | Keep; delete `trading_repo.py`; add new repositories (5.6) |
| `schemas` | Event payloads and API models | Keep; delete `sample_events.py` and its exported schemas; remove `trading_mode` |
| `domain`, `clock`, `config`, `observability`, `events` | Basic types, market calendar, settings, metrics, Kafka producer and consumer | Keep |
| `market_data` | Angel One and Kite data clients | Keep |
| `tenancy`, `security`, `quotas` | Workspace context, login, rate limits | Keep (single workspace) |
| `alerts` | Alert rule language | Keep |
| `trading` | Orders, risk, broker | **Delete** |

### 5.3 Backend services (`backend/services/`)

| Service | Port | Purpose | Action |
|---|:-:|---|---|
| `gateway` | 8004 | REST API and streaming | Keep; remove trading; add agent routes |
| `push` | 8003 | Live quotes over WebSocket | Keep |
| `tick_ingest` | 8002 | Live ticks from Angel One | Keep; delete unused `broker_auth.py` |
| `stream_engine` | 8001 | Bars and intraday signals | Keep; delete unused `state_store.py` |
| `technical_analyst` | 8008 | Intraday Technical agent | Keep; move onto the agent contract |
| `belief_engine` | 8005 | Live belief updates from evidence on the bus | Keep |
| `ranking` | 8006 | Screener lists | Keep |
| `sentinel` | 8007 | Alerts | Keep; drop holdings scope |
| `auditor` | none | Daily forecasts, beliefs, scoring (library used by workflows) | Keep; delete trading and reconciliation modules and `checklist.py` |
| `tenant` | none | Accounts (used by gateway) | Keep |
| `scouts/price` | none | Instruments, daily bars, corporate actions | Keep; wire in `corp_actions.py` |
| `scouts/news` | none | News and filings ingest | Finish |
| `sample` | none | Template service | **Delete** |

### 5.4 Workflows, replay, scripts, data

| Path | Purpose | Action |
|---|---|---|
| `backend/workflows/src/stocksense_workflows/workflows.py` | Deep analysis and daily workflows | Keep; expand deep analysis; remove proposal step |
| `.../activities.py` | Workflow steps | Keep; remove trading, reconciliation, platform switch |
| `.../worker.py`, `client.py`, `paths.py` | Worker and client | Keep; drop trading registration |
| `.../trading.py`, `trading_activities.py` | Trading workflow | **Delete** |
| `backend/replay/` | Deterministic replay and recording | Keep; delete `trading_sim.py`, `slippage_report.py`, `manifests/sample.yaml` |
| `backend/migrations/` | Database schema | **Keep every file.** Never delete or edit an applied migration |
| `backend/topics.yaml` | Kafka topics | Keep; remove `sample.*` topics |
| `backend/universes/nifty50.txt` | Stock list | Keep; add `nifty100.txt` later |
| `backend/scripts/run_services`, `run_migrations`, `create_topics`, `wait_for_infra`, `reset_dev`, `create_login_roles` | Running the stack | Keep |
| `backend/scripts/run_eod`, `rebuild_beliefs`, `run_calibration`, `seed_universe`, `temporal_schedule`, `record_session` | Daily run, backfill, calibration, recording | Keep |
| `backend/scripts/run_llm_eval` | Agent evaluation | Keep |
| `backend/scripts/export_api_docs`, `export_ts_types` | Generated API docs and frontend types | Keep |
| `backend/scripts/paper_report`, `platform_killswitch`, `resolve_reconciliation`, `run_slippage_report`, `run_trading_replay`, `pre_session_check`, `usage_rollup` | Trading and billing | **Delete** |

### 5.5 Frontend (`frontend/src/`)

| Path | Purpose | Action |
|---|---|---|
| `pages/LandingPage.tsx`, `LoginPage.tsx` | Entry | Keep; update landing copy to the agent story |
| `pages/DashboardPage.tsx` | All stocks | Finish (never empty, agent dots) |
| `pages/StockPage.tsx` | Stock detail | Finish (agent panel, chart, evidence drawer) |
| `pages/ChatPage.tsx`, `AlertsPage.tsx` | Chat, alerts | Keep |
| `pages/CalibrationPage.tsx` | Track record | Finish (rename to Track record, per-agent trust) |
| `pages/TradingPage.tsx`, `SettingsPage.tsx` | Trading, placeholder | **Delete** |
| `components/ui/ApprovalConfirm.tsx`, `components/state/ModeBadge.tsx` | Trading approval, paper/live badge | **Delete** |
| `queries/useTrading.ts` | Trading data | **Delete** |
| `components/data/*`, `components/state/*` (others), `components/ui/*` (others), `components/chat/*`, `components/layout/*` | Shared UI | Keep |
| `components/brand/*` | Logo and landing animation | Keep (it is your visual identity) |
| `api/socket.ts`, `api/useLiveQuotes.ts` | Live quotes | Keep |
| `lib/*`, `queries/*` (others), `copy.ts`, `styles/*`, `types/*` | Infrastructure | Keep; move pages to `types/generated.ts` |

### 5.6 New files to create

| Path | Purpose | Phase |
|---|---|:-:|
| `backend/packages/agents/src/stocksense_agents/base.py` | `Analyst` protocol, `AnalysisContext`, `AgentReport`, `EvidenceItem`, `SourceRef` | 2 |
| `backend/packages/agents/src/stocksense_agents/analysts/__init__.py` | Agent registry (`ANALYSTS`) | 2 |
| `.../analysts/technical.py` | Technical agent wrapping `belief/evidence.py` | 2 |
| `.../analysts/quant.py` | Quant agent wrapping the forecaster | 2 |
| `.../analysts/regime.py` | Regime agent using `quant/regime.py` | 2 |
| `.../analysts/news.py` | News & Filings agent using `event_analyst.py` | 3 |
| `.../analysts/fundamental.py` | Fundamental agent | 4 |
| `.../analysts/flow.py` | Flow agent | 4 |
| `backend/packages/agents/prompts/` (`extract_event@v1.md`, `explain_fundamentals@v1.md`, `critique@v1.md`, `narrate_report@v1.md`) | Versioned prompts, loaded by id and version | 3 |
| `backend/packages/belief/src/stocksense_belief/sources.py` | Evidence types and half-lives for `regime.*`, `event.*`, `fundamental.*`, `flow.*` | 2 to 4 |
| `backend/migrations/0034_agent_reports.sql` | `ledger.agent_reports` (one row per agent per run) and the agents and challenges columns of `ledger.analysis_reports` | 2 |
| `backend/migrations/0035_news.sql` | Feed payloads and health, extraction ledger, document events | 3 |
| `backend/migrations/0036_financials.sql` | `market.financial_results` (quarterly numbers, `known_time`) | 4 |
| `backend/migrations/0037_flows.sql` | `market.deals`, `market.institutional_flows` | 4 |
| `backend/migrations/0033_pipeline_runs.sql` | `ledger.pipeline_runs` (step, status, counts, duration) | 1 |
| `backend/packages/data_access/src/stocksense_data_access/agent_reports_repo.py` | Store and read agent reports | 2 |
| `.../financials_repo.py`, `.../flows_repo.py`, `.../pipeline_runs_repo.py` | Repositories for the new tables | 1 to 4 |
| `backend/services/scouts/fundamentals/` | Results ingest (add it to `members` in `backend/pyproject.toml`; scouts are listed one by one there) | 4 |
| `backend/services/scouts/flows/` | Deals and flows ingest (same note) | 4 |
| `backend/services/scouts/news/src/stocksense_news_scout/sources.py` | Feed list (BSE announcements, news RSS) with health checks | 3 |
| `backend/services/gateway/src/stocksense_gateway/routers/agents.py` | `/v1/agents`, `/v1/stocks/{symbol}/agents` | 2 |
| `backend/workflows/src/stocksense_workflows/agent_activities.py` | One activity per agent, skeptic, combine | 2 |
| `backend/tests/agents/test_contract.py` | Every registered agent obeys the contract rules in 3.2 | 2 |
| `backend/replay/evals/datasets/news_real_v1.jsonl` | 150 to 200 labelled real announcements | 3 |
| `frontend/src/components/agents/AgentCard.tsx`, `AgentPanel.tsx`, `SkepticPanel.tsx`, `AgentDots.tsx` | Agent UI | 2 |
| `frontend/src/components/ui/Drawer.tsx`, `frontend/src/components/data/EvidenceDrawer.tsx` | Evidence source view | 2 |
| `frontend/src/components/data/PriceChart.tsx` | Price with forecast range (inline SVG, no chart library) | 5 |
| `frontend/src/pages/AnalysisPage.tsx`, `frontend/src/queries/useAgents.ts`, `useAnalysis.ts` | Report page and data | 2 |
| `docs/ARCHITECTURE.md` (rewrite), `docs/AGENTS.md`, `docs/DATA-SOURCES.md` | Documentation | 6 |
| `docs/adr/0023-multi-agent-platform-scope.md` | Records decisions D-A to D-H | 0 |

### 5.7 Final folder structure

The project keeps its current layout. Nothing is merged or moved between top-level folders; trading and scaffolding
leave, and the new agent pieces are added where the existing code already lives.

Tags: **[new]** created during the build, **[changed]** kept but extended, **[removed]** deleted in section 6. Folders
with no tag stay as they are. Each package and service keeps its own `src/`, `tests/`, `pyproject.toml` and `README.md`.

```text
StockSense-AI/
├── README.md                     overview, rewritten in phase 6                     [changed]
├── RUNNING.md                    start, stop, troubleshoot                          [changed]
├── Makefile                      every command you run                              [changed]
├── .env.example                  settings template, trading settings removed       [changed]
├── CLAUDE.md  CONTRIBUTING.md  CHANGELOG.md  SECURITY.md
├── REMAINING-WORK.md             moved to docs/archive/                             [removed]
├── .github/
│   ├── workflows/                ci.yml, migrations.yml, evals.yml, release.yml
│   └── ISSUE_TEMPLATE/
│
├── backend/                      Python, one uv workspace
│   ├── pyproject.toml            workspace members; add the two new scouts          [changed]
│   ├── uv.lock
│   ├── topics.yaml               Kafka topics, sample.* removed                     [changed]
│   ├── universes/
│   │   ├── nifty50.txt
│   │   └── nifty100.txt                                                             [new]
│   │
│   ├── packages/                 shared libraries
│   │   ├── agents/               every agent's logic
│   │   │   ├── src/stocksense_agents/
│   │   │   │   ├── base.py               agent contract: Analyst, AgentReport        [new]
│   │   │   │   ├── analysts/                                                         [new]
│   │   │   │   │   ├── __init__.py       registry of the six analysts
│   │   │   │   │   ├── technical.py
│   │   │   │   │   ├── quant.py
│   │   │   │   │   ├── regime.py
│   │   │   │   │   ├── news.py
│   │   │   │   │   ├── fundamental.py
│   │   │   │   │   └── flow.py
│   │   │   │   ├── conductor.py          routes questions                            [changed]
│   │   │   │   ├── event_analyst.py      LLM event extraction with quotes
│   │   │   │   ├── skeptic.py            code checks                                 [changed]
│   │   │   │   ├── skeptic_llm.py        LLM critique, wired into reports            [changed]
│   │   │   │   ├── narrator.py           reports and chat answers
│   │   │   │   ├── quotes.py  numbers.py  facts.py  evals.py
│   │   │   │   └── proposal_sanity.py    trading check                               [removed]
│   │   │   └── prompts/                  versioned prompt files                      [new]
│   │   ├── belief/               evidence to probabilities, trust weights
│   │   │   └── src/stocksense_belief/sources.py  new evidence types                  [new]
│   │   ├── quant/                volatility, ranges, scoring, regime model
│   │   ├── llm_client/           the single gateway to the LLM
│   │   ├── documents/            chunking, tagging, clustering of documents
│   │   ├── tools/                read-only tools agents may call                     [changed]
│   │   ├── data_access/          database and Redis repositories                     [changed]
│   │   │   └── src/stocksense_data_access/
│   │   │       ├── agent_reports_repo.py                                             [new]
│   │   │       ├── financials_repo.py                                                [new]
│   │   │       ├── flows_repo.py                                                     [new]
│   │   │       ├── pipeline_runs_repo.py                                             [new]
│   │   │       └── trading_repo.py                                                   [removed]
│   │   ├── schemas/              event payloads and API models                       [changed]
│   │   ├── market_data/          Angel One and Kite clients
│   │   ├── events/               Kafka producer and consumer
│   │   ├── alerts/               alert rule language
│   │   ├── domain/  clock/  config/  observability/
│   │   ├── tenancy/  security/  quotas/      single workspace, login, LLM rate limits
│   │   └── trading/              orders, risk, broker                                [removed]
│   │
│   ├── services/                 processes that run
│   │   ├── gateway/              REST API, port 8004                                 [changed]
│   │   │   └── src/stocksense_gateway/routers/
│   │   │       ├── agents.py                                                         [new]
│   │   │       └── trading.py                                                        [removed]
│   │   ├── push/                 live quotes to the browser, port 8003
│   │   ├── tick_ingest/          live ticks from Angel One, port 8002
│   │   ├── stream_engine/        bars and intraday signals, port 8001
│   │   ├── technical_analyst/    intraday Technical agent, port 8008                 [changed]
│   │   ├── belief_engine/        live belief updates, port 8005
│   │   ├── ranking/              screener lists, port 8006                           [changed]
│   │   ├── sentinel/             alerts, port 8007                                   [changed]
│   │   ├── auditor/              daily forecasts, beliefs, scoring (a library)       [changed]
│   │   ├── tenant/               accounts, used by the gateway
│   │   ├── scouts/
│   │   │   ├── price/            instruments, daily bars, corporate actions          [changed]
│   │   │   ├── news/             announcements and news                              [changed]
│   │   │   ├── fundamentals/     quarterly results                                   [new]
│   │   │   └── flows/            bulk and block deals, FII and DII                   [new]
│   │   └── sample/               template service                                    [removed]
│   │
│   ├── workflows/                Temporal: daily run and deep analysis               [changed]
│   │   └── src/stocksense_workflows/
│   │       ├── workflows.py      EodWorkflow, DeepAnalysisWorkflow (7 stages)
│   │       ├── activities.py
│   │       ├── agent_activities.py   one activity per agent                          [new]
│   │       ├── worker.py  client.py  paths.py
│   │       └── trading.py  trading_activities.py                                     [removed]
│   │
│   ├── replay/                   replay, evaluation data and reports                 [changed]
│   │   ├── evals/datasets/news_real_v1.jsonl   labelled real announcements           [new]
│   │   ├── manifests/sessions/   recorded market sessions
│   │   ├── models/production.json
│   │   └── reports/              calibration, backfill and LLM evaluation reports
│   │
│   ├── migrations/               all existing files stay; 0033 to 0037 added         [changed]
│   ├── scripts/                  operator commands; trading scripts removed          [changed]
│   └── tests/
│       ├── unit/  integration/  replay/
│       └── agents/test_contract.py   every agent obeys the contract                  [new]
│
├── frontend/                     React, Vite, TypeScript
│   └── src/
│       ├── App.tsx               routes                                              [changed]
│       ├── pages/
│       │   ├── LandingPage.tsx  LoginPage.tsx
│       │   ├── DashboardPage.tsx         all stocks, agent dots                      [changed]
│       │   ├── StockPage.tsx             agent panel, chart, evidence drawer         [changed]
│       │   ├── AnalysisPage.tsx          live agent progress and report              [new]
│       │   ├── ChatPage.tsx  AlertsPage.tsx
│       │   ├── CalibrationPage.tsx       becomes Track record, trust per agent       [changed]
│       │   └── TradingPage.tsx  SettingsPage.tsx                                     [removed]
│       ├── components/
│       │   ├── agents/           AgentCard, AgentPanel, AgentDots, SkepticPanel      [new]
│       │   ├── data/             ScenarioBar, RangeBar, RegimeChip, EvidenceDrawer,
│       │   │                     PriceChart                                          [changed]
│       │   ├── ui/               Dialog, Tabs, Toast, Drawer [new];
│       │   │                     ApprovalConfirm [removed]
│       │   ├── state/            badges, empty, error, loading; ModeBadge [removed]
│       │   ├── layout/  chat/  brand/
│       ├── queries/              useAgents.ts, useAnalysis.ts [new]; useTrading.ts [removed]
│       ├── api/                  live quote socket
│       ├── lib/  routes/  styles/  types/  test/
│       └── copy.ts               user-facing text                                    [changed]
│
├── infra/
│   ├── compose/docker-compose.infra.yml   local-only ports                            [changed]
│   ├── prometheus/  grafana/  otel/       kept, off by default
│
├── tools/dev-dashboard/          old debug page                                      [removed]
│
└── docs/
    ├── MULTI-AGENT-PLATFORM-PLAN.md       this plan
    ├── README.md  ARCHITECTURE.md  TRD.md  PRD.md  UI-SPEC.md  API.md                [changed]
    ├── AGENTS.md                 one page per agent                                  [new]
    ├── DATA-SOURCES.md           every source, its terms and history                 [new]
    ├── RESULTS.md                evaluation results                                  [new]
    ├── PHASE-00 to PHASE-06      kept as build history
    ├── FOLDER-STRUCTURE.md  conventions.md                                           [changed]
    ├── adr/                      0023-multi-agent-platform-scope.md                  [new]
    ├── research/                 broker.md moved to archive
    ├── runbooks/                 trading and tenant runbooks removed                 [changed]
    └── archive/                  REMAINING-WORK, PHASE-07, PHASE-08, trading-policy,
                                  compliance, MULTI-TENANCY, broker research          [new]
```

**Where a new agent goes.** Each analyst is one file in `backend/packages/agents/src/stocksense_agents/analysts/`.
If it needs new data, add a scout in `backend/services/scouts/`, a migration and a repository in
`backend/packages/data_access/`. Add its evidence types to `backend/packages/belief/src/stocksense_belief/sources.py`
and its UI card through `frontend/src/components/agents/`. The contract test then checks it automatically.

---

## 6. Cleanup: files to delete and how

> **Status, 3 December 2026: done** on branch `chore/agent-platform-cleanup` (tag `v0-before-agent-rescope`
> marks the state before). Two deliberate differences from the steps below: `sample_events.py` and its exported
> schemas were **kept**, because the event-bus tests (envelope, producer, consumer, dead-letter queue, replay) use
> them as their fixture; and the `crontab` line was left for you to fix by hand. Bug B1 was fixed as part of this.

Run everything from the repository root. **Do the steps in order. After each step run the check and commit.** If a
check fails, fix the listed edits before moving on.

### 6.0 Safety first

```bash
git status
```

Commit or deliberately discard your current uncommitted work first (the metric change in `postgres.py`, the alert
rule, the new integration test and the untracked reports). Then tag the current state so nothing is ever lost:

```bash
git tag v0-before-agent-rescope
```

```bash
git push origin v0-before-agent-rescope
```

```bash
git switch -c chore/agent-platform-cleanup
```

The check used after every step:

```bash
make lint && make typecheck && make test && make fe-lint && make fe-test && make fe-build
```

### 6.1 Disk junk (not in git, about 11.3 GB)

```bash
make stop
```

```bash
rm -f backend/logs/services/*.log
```

```bash
rm -rf backend/logs/2026-* logs .venv .mypy_cache .ruff_cache .pytest_cache frontend/dist
```

```bash
find . -name .DS_Store -not -path "./.git/*" -delete
```

`.venv`, `.mypy_cache` and friends at the **root** are left over from before the backend/frontend split; the real
environment is `backend/.venv`, which stays.

Also fix your crontab line that runs `infra/scripts/record_session` (the script now lives at
`backend/scripts/record_session`): run `crontab -e` and change the path, or remove the line.

### 6.2 Step 1: sample service and dev dashboard

```bash
git rm -r backend/services/sample tools/dev-dashboard backend/replay/manifests/sample.yaml backend/tests/replay/test_sample_replay_determinism.py backend/packages/schemas/src/stocksense_schemas/sample_events.py backend/packages/schemas/exported/sample.created.schema.json backend/packages/schemas/exported/sample.processed.schema.json
```

Edits:

- [ ] `backend/packages/schemas/src/stocksense_schemas/__init__.py`: remove the `sample_events` import and the two names from `__all__`.
- [ ] `backend/packages/schemas/src/stocksense_schemas/export.py`: remove `"stocksense_schemas.sample_events"`.
- [ ] `backend/topics.yaml`: remove the four `sample.*` topics.
- [ ] `backend/replay/tests/test_player.py`: point it at a session manifest under `backend/replay/manifests/sessions/` or a small fixture instead of `sample.yaml`.
- [ ] Update the comments that mention `tools/dev-dashboard` in `backend/services/gateway/src/stocksense_gateway/main.py` (the CORS block), `frontend/src/lib/config.ts` and `frontend/src/lib/auth.ts`, and drop the dashboard's port from the CORS rule if nothing else needs it.
- [ ] `cd backend && uv lock`.

Commit: `chore: remove the sample service and the dev dashboard`

### 6.3 Step 2: trading, backend

```bash
git rm -r backend/packages/trading backend/packages/agents/src/stocksense_agents/proposal_sanity.py backend/packages/agents/tests/test_proposal_sanity.py backend/packages/data_access/src/stocksense_data_access/trading_repo.py backend/services/gateway/src/stocksense_gateway/routers/trading.py backend/workflows/src/stocksense_workflows/trading.py backend/workflows/src/stocksense_workflows/trading_activities.py backend/workflows/tests/integration/test_trade_workflow.py backend/services/auditor/src/stocksense_auditor/trading_job.py backend/services/auditor/src/stocksense_auditor/reconciliation.py backend/services/auditor/src/stocksense_auditor/checklist.py backend/services/auditor/tests/test_reconciliation.py backend/services/auditor/tests/test_checklist.py backend/replay/src/stocksense_replay/trading_sim.py backend/replay/src/stocksense_replay/slippage_report.py backend/replay/tests/test_trading_sim.py backend/replay/tests/test_slippage_report.py backend/scripts/paper_report backend/scripts/platform_killswitch backend/scripts/resolve_reconciliation backend/scripts/run_slippage_report backend/scripts/run_trading_replay backend/scripts/pre_session_check backend/scripts/usage_rollup
```

Edits (each one was found by searching for the deleted names):

- [ ] `backend/packages/agents/pyproject.toml` and `backend/replay/pyproject.toml`: remove `stocksense_trading` from dependencies and `[tool.uv.sources]`.
- [ ] `backend/packages/data_access/src/stocksense_data_access/__init__.py`: remove `MarketSnapshot`, `TradingRepository`.
- [ ] `backend/replay/src/stocksense_replay/__init__.py`: remove the `slippage_report` and `trading_sim` imports.
- [ ] `backend/services/gateway/src/stocksense_gateway/main.py`: remove the `trading` router import and `include_router`, `TradeProposalWorkflow`, `cancel_open_orders`, `trading_repo`, `set_killswitch` and proposal signalling.
- [ ] `backend/workflows/src/stocksense_workflows/worker.py`: register only `DeepAnalysisWorkflow` and `EodWorkflow` and their activities.
- [ ] `backend/workflows/src/stocksense_workflows/workflows.py`: remove the `propose_trades_for_day` step and child workflows from `EodWorkflow`.
- [ ] `backend/workflows/src/stocksense_workflows/activities.py`: remove `reconcile_positions`, `read_platform_switch`, `TradingRepository` and `propose_trades_for_day`.
- [ ] `backend/services/sentinel/src/stocksense_sentinel/main.py` and `engine.py`: remove `TradingRepository` and the `holdings` scope (keep `universe` and `watchlist`).
- [ ] `backend/packages/tools/src/stocksense_tools/registry.py` and its test: remove `get_holdings` and `TradingPort`.
- [ ] `backend/packages/schemas/src/stocksense_schemas/api_models.py`: remove `trading_mode`; update `backend/services/gateway/tests/test_system_status.py`.
- [ ] `backend/services/gateway/tests/test_main.py`, `backend/tests/integration/test_repositories_tenant.py`, `backend/tests/integration/conftest.py`: remove the trading test cases.
- [ ] `Makefile`: nothing to change for these scripts; check `make help`-style targets still resolve.
- [ ] Regenerate: `cd backend && uv lock && uv run scripts/export_api_docs && uv run scripts/export_ts_types`.

**Do not** delete the `trading.*` tables or their migrations in this step. `packages/tenancy` lists them in
`TENANT_TABLES` and the isolation tests compare that list with the database. A later, optional migration can drop the
schema and update the list together.

Commit: `refactor: remove the trading path; StockSense is analysis only`

### 6.4 Step 3: trading, frontend

```bash
git rm frontend/src/pages/TradingPage.tsx frontend/src/pages/SettingsPage.tsx frontend/src/queries/useTrading.ts frontend/src/components/ui/ApprovalConfirm.tsx frontend/src/components/ui/ApprovalConfirm.test.tsx frontend/src/components/state/ModeBadge.tsx
```

Edits:

- [ ] `frontend/src/App.tsx`: remove the `/trading` and `/settings` routes and imports.
- [ ] `frontend/src/components/layout/AppShell.tsx`: remove the Trading and Settings nav entries and the "PAPER" label; rename "Calibration" to "Track record".
- [ ] `frontend/src/types/api.ts`: remove proposal, order and kill-switch types.
- [ ] `frontend/src/copy.ts` and `copy.test.ts`: remove trading messages.

Commit: `refactor(frontend): remove trading and the settings placeholder`

### 6.5 Step 4: unused modules

```bash
git rm backend/services/tick_ingest/src/stocksense_tick_ingest/broker_auth.py backend/services/tick_ingest/tests/test_broker_auth.py backend/services/stream_engine/src/stocksense_stream_engine/state_store.py backend/services/stream_engine/tests/test_state_store.py backend/pipelines/.gitkeep backend/tests/fault/.gitkeep backend/tests/load/.gitkeep backend/tests/property/.gitkeep backend/tests/integration/.gitkeep
```

Keep (they are unused now but needed by the plan): `quant/regime.py`, `agents/skeptic_llm.py`,
`documents/clustering.py`, `scouts/price/corp_actions.py`, `packages/tools`.

Edits: remove mentions of the deleted modules from `backend/services/tick_ingest/README.md` and
`backend/services/stream_engine/README.md`.

Commit: `chore: remove modules nothing uses`

### 6.6 Step 5: documents and runbooks

```bash
mkdir -p docs/archive
```

```bash
git mv REMAINING-WORK.md docs/PHASE-07-risk-oms-paper-trading.md docs/PHASE-08-live-trading-and-launch.md docs/trading-policy.md docs/compliance.md docs/MULTI-TENANCY.md docs/research/broker.md docs/archive/
```

```bash
git rm docs/runbooks/broker-outage.md docs/runbooks/kill-switch.md docs/runbooks/reconciliation-mismatch.md docs/runbooks/stuck-order.md docs/runbooks/tenant-data-request.md
```

```bash
git rm backend/replay/reports/paper-2026-10-07.md backend/replay/reports/slippage-vs-quotes-2026-10-13.md backend/replay/reports/trading-replay-h5-2026-10-13.md
```

Then delete the superseded draft (it is not in git):

```bash
rm docs/CAPSTONE-AUDIT-AND-PLAN.md
```

Edits:

- [ ] `README.md`, `RUNNING.md`, `docs/README.md`, `docs/FOLDER-STRUCTURE.md`: remove trading, Phase 07 and 08, and multi-tenancy claims; link to this plan. (Full rewrite happens in phase 6.)
- [ ] `docs/adr/0022-live-order-broker-path.md`: set status to "superseded by ADR-0023".
- [ ] Write `docs/adr/0023-multi-agent-platform-scope.md`.

Commit: `docs: archive trading and launch documents; adopt the multi-agent plan`

### 6.7 Step 6: lighter default start

- [ ] `infra/compose/docker-compose.infra.yml`: bind every published port to `127.0.0.1` (for example `"127.0.0.1:5432:5432"`); keep Prometheus, Grafana and the OTel collector behind their existing profile so `make up` does not start them.
- [ ] `backend/packages/config` settings: default the trace exporter to off when `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` is unset.
- [ ] `backend/scripts/run_services`: bind each service to `127.0.0.1`; send logs through a rotating handler (for example 20 MB times 3 files).
- [ ] `.env`: set `GATEWAY_AUTH_DISABLED=false` once login works in the frontend.

Commit: `chore: local-only ports, log rotation, tracing off by default`

### 6.8 What you have after cleanup

About 4,000 fewer lines of non-test code, no dead pages, one clear purpose, and a test suite that is still green.

---

## 7. Bugs to fix before building

> **Status, 3 December 2026:** B1 to B8 are fixed on `chore/agent-platform-cleanup`.
> - B2: the 16:00 run refreshed the bars; the missed sessions (26 November to 2 December) were backfilled. GRASIM
>   had silently missed six sessions because one broker call failed and the error was swallowed; failed symbols
>   are now retried once and logged.
> - B3: the schedule itself fired today. The real fault was that a run only processed today, so days missed while
>   the laptop was off stayed empty. Each run now issues every missed session first (up to 30).
> - B4: the October workflow was terminated. Rule from now on: a field added to a workflow input gets a default.
> - B5 to B8: real day change, last-close fallback, every stock on the dashboard ranked by its move from the base
>   rate, horizon switch. Until B9 is fixed, the dashboard says "passes checks", not "edge".
> - B9 (fixed the same day): an edge is now a move of at least 2 points away from the horizon's base rate whose
>   size has beaten the base rate before (mean Brier gain above zero over at least 100 resolved cases at the same
>   horizon), fitted point in time in `packages/belief/src/stocksense_belief/track.py`. Beliefs before 3 December
>   keep the old rule so past days rebuild exactly. Result on 3 December: 1 edge in 150 beliefs.
> - B10: the report, the API and the Track record page now compare the belief with each model on identical
>   forecasts only, and say not to compare the own-history rows.
> - B11: Angel One history is adjusted for older splits and bonuses (checked on six), so no factor is applied. A new
>   action is **not** adjusted at once: TECHM fell 47.6% on 30 November and was still unadjusted on 3 December. A
>   step of 30% or more now makes the stock no edge with that reason, is never scored across, is left out of the
>   market return, and keeps the refresh looking back far enough to pick up a late restatement, which then
>   rewrites that stock's stored history. `corp_actions.py` stays unused.
> - 14 TECHM forecasts that had been scored against the unadjusted drop were reset to open on 3 December (copy
>   of the old rows in `backend/logs/techm-forecast-reset-2026-12-03.csv`, not in git). The daily run holds them
>   until the provider restates TECHM.
> - The likelihood-ratio fit now leaves out sessions touched by such a step (12 of 23,000 on 3 December; the
>   largest change to any ratio was 0.872 to 0.848). It applies from the next daily fit; the 3 December table is
>   kept as issued. Still affected until the restatement: TECHM beliefs resolved since 30 November carry an
>   inflated volatility and are still used by the reliability, tempering and move-size fits.
> - B12: the daily run computes a market regime (calm or volatile, two-state HMM on the equal-weighted universe,
>   relative to the stored history) and the top bar shows it. Turning it into `regime.*` evidence is still phase 2.
>
> **Research finding behind B9** (resolved official beliefs to 2 December; gain is base-rate Brier minus belief
> Brier, so positive means the belief helped; t ignores same-day correlation and overlapping horizons, so it
> overstates certainty):
>
> | Horizon | Move | Cases | Mean gain | Beat base rate | Naive t |
> |:-:|---|--:|--:|--:|--:|
> | 1d | under 2 pts | 6,860 | +0.0004 | 39% | 3.65 |
> | 1d | 2 to 4 pts | 747 | -0.0003 | 49% | -0.19 |
> | 1d | 4 to 6 pts | 157 | +0.0004 | 42% | 0.08 |
> | 5d | 2 to 4 pts | 326 | +0.0031 | 63% | 1.66 |
> | 5d | 4 to 6 pts | 181 | +0.0046 | 60% | 1.07 |
> | 5d | 6 to 10 pts | 159 | -0.0233 | 41% | -3.52 |
> | 20d | 6 to 10 pts | 87 | -0.0317 | 29% | -3.57 |
> | 20d | 10 pts or more | 74 | -0.0764 | 20% | -3.79 |
>
> Large moves at 5 and 20 days were harmful: the price-only evidence overreacts. None of the helpful buckets is
> clearly significant. This is the baseline the new agents (news, fundamentals, flows) have to improve on.

| ID | Bug | Where | Fix | Done when |
|---|---|---|---|---|
| B1 | One test fails: the new metric name contains "tenant" and the lint rejects it | `backend/packages/data_access/src/stocksense_data_access/postgres.py`, `backend/tests/unit/test_security_boundaries.py` | Make the lint look for a `labelnames` argument containing "tenant" rather than any mention, or rename the metric | `make test` green |
| B2 | Daily bars stop at 25 November; every belief says "market data is stale" | Daily workflow | Run the catch-up (`make eod` for each missed date), then fix B3 | Latest bar is yesterday |
| B3 | Scheduled daily run stalled (5 missed catch-up windows) | `backend/scripts/temporal_schedule`, Temporal | Re-register the schedule; start each run with the scheduled date (register item Q-19); add a "catch up all missed sessions" step | 5 consecutive unattended runs |
| B4 | A deep-analysis workflow from 13 October fails forever (`AnalysisRequest` gained `tenant_id`) | Temporal | Terminate `deep-SBIN-h5-2026-10-13`; give workflow inputs defaults when adding fields | No repeating traceback in the worker log |
| B5 | Day change always `+0.00 (0.00%)` | `routers/dashboard.py`, `routers/stocks.py` | Compute from the previous daily close | Real change shown |
| B6 | Stock page is a 404 when there is no live quote | `routers/stocks.py` | Fall back to the last daily close | Page loads after hours with the broker off |
| B7 | Dashboard is empty when every stock is "no edge" | `routers/screener.py`, `DashboardPage.tsx` | Return every stock with its probabilities and reasons; sort by how far each is from normal | All 50 rows always visible |
| B8 | Dashboard belief horizon hard-coded to 5 | `routers/dashboard.py` | Accept `horizon` parameter | Switcher works |
| B9 | "Has an edge" almost always means "range is most likely" (16,709 of 16,710 cases) | `packages/belief/src/stocksense_belief/no_edge.py` | Judge a belief by how far it moved from the base rate, not by its largest probability | Section 9 quality bar |
| B10 | Calibration report compares the belief and the baseline over different periods | `services/auditor/src/stocksense_auditor/eod.py` report writer | Compare only identical symbol, date and horizon sets | Like-for-like table |
| B11 | Corporate actions are never applied | `services/scouts/price/.../corp_actions.py` unused | Verify whether Angel One prices are adjusted; if not, apply the factors | Test on 5 known splits or bonuses |
| B12 | Regime never shown | `quant/regime.py` unused | Phase 2 Regime agent | Regime chip shows a value |

---

## 8. Build plan, phase by phase

Estimates assume about 20 hours a week. Tell me your deadline and I will fit the phases to it.

```mermaid
flowchart LR
    P0["Phase 0<br/>Cleanup and bugs<br/>1 to 2 weeks"] --> P1["Phase 1<br/>Reliable daily pipeline<br/>1 week"]
    P1 --> P2["Phase 2<br/>Agent contract, 3 price agents,<br/>deep analysis, agent UI<br/>3 weeks"]
    P2 --> P3["Phase 3<br/>News and Filings agent<br/>3 weeks"]
    P2 --> P4["Phase 4<br/>Fundamental and Flow agents<br/>3 weeks"]
    P3 --> P5["Phase 5<br/>Skeptic, trust per agent, UI polish<br/>2 weeks"]
    P4 --> P5
    P5 --> P6["Phase 6<br/>Evaluation, docs, demo<br/>2 weeks"]
```

Total: about 15 weeks. Phases 3 and 4 can overlap.

### Phase 0: cleanup and bugs (weeks 1 to 2)

- [x] Section 6, all steps, each committed with tests green. The two deliberate differences are noted at the top of
  section 6; the `crontab` path is still to be fixed by hand.
- [x] Bugs B1 to B8 from section 7. B3's own test, 5 consecutive unattended runs, has not been observed yet.
- [x] ADR-0023 written.
- **Done when:** `make check` passes, the dashboard lists all 50 stocks with real day change, nothing trading-related is
  visible, `make run` uses local-only ports.

### Phase 1: a daily pipeline you can trust (week 3)

- [x] Migration `0033_pipeline_runs.sql` and `pipeline_runs_repo.py`; every daily step records status, counts and time.
- [x] `EodWorkflow` steps: refresh bars, the daily cycle and alerts are separate activities; inside the cycle,
  catch-up, forecasts, beliefs, resolve (including the trust and move-size fits), calibration and report are
  recorded one by one, then `cycle` once all finished. "Ingest documents" and "run agents" arrive with phases 2
  and 3. Ranking stays an event-driven service.
- [x] Catch-up for every missed session (B3); the run is for the scheduled date, however late, and is labelled a
  backfill if a later session has already closed.
- [x] `GET /v1/system/status` returns the last completed run and the data age; the top bar shows it, red when a
  whole trading day is missing.
- [x] Corporate actions (B11).
- [x] Checked on the real stack (4 December): migration 0033 applied, 1,021 tests passed including integration,
  a daily workflow for 3 December completed with every step recorded, and the top bar showed the data date and
  the last run. The red "days behind" state is covered by tests only.
- [x] Found and fixed during that check: the broker returns today's unfinished daily bar during market hours, which
  a refresh would have stored for good. Today's bar is now stored only after 15:45 IST.
- **Done when:** the daily run has completed unattended for 5 trading days and the UI shows its time.

### Phase 2: the agent framework and the first three agents (weeks 4 to 6)

Backend:

- [x] `agents/base.py` with the contract in 3.2.
- [x] `analysts/technical.py`, `analysts/quant.py`, `analysts/regime.py` wrapping existing code. The regime agent
  fits a two-state HMM (calm, volatile) on the equal-weighted universe, not on Nifty 50 index returns, and emits
  `regime.*` evidence when the state changes. It is shown as context and is not scored.
- [x] `analysts/__init__.py` registry; `tests/agents/test_contract.py` checks: point-in-time, sources on every
  evidence item, failures reported as a status, deterministic output.
- [x] Migration `0034_agent_reports.sql` (`ledger.agent_reports`, plus `agents` and `challenges` on
  `ledger.analysis_reports`), `agent_reports_repo.py`.
- [x] `DeepAnalysisWorkflow` runs the analysts in parallel and reports each as it finishes. The "refresh inputs"
  stage became `pin_snapshot`, which reports how stale the data is. A report is labelled partial when an agent gave
  no view. Asking again on the same day returns the finished run.
- [x] The daily run calls the same analysts, as a recorded "agents" step.
- [x] `routers/agents.py`; `POST /v1/analysis/{symbol}`, `GET /v1/analysis/runs/{id}` and `/stream`.
- [ ] Add `regime` to the belief engine's `SOURCES`. Left out on purpose: the market regime changes too rarely, and
  for every stock at once, to fit a ratio that means anything yet.

Frontend:

- [x] `AgentCard`, `AgentPanel` with the evidence drawer, `AgentDots`, `SkepticPanel`.
- [x] Stock page gains the agent panel and evidence drawer.
- [x] `AnalysisPage` with live per-agent progress, then the report.
- [x] Dashboard gains agent dots per stock.

- [x] Checked on the real stack (4 December): 1,048 backend and 104 frontend tests passed; a daily workflow stored
  150 agent reports (TECHM's technical and quant views are "no data" because of its unadjusted price jump); a deep
  analysis of DRREDDY showed three agents finishing, the Skeptic and a cited report.
- Not yet done: a new skew or range-change signal for the quant agent; the LLM critique in the Skeptic (phase 5).
- **Done when:** clicking "Analyse TCS" shows three agents finishing live, a combined view and a cited report, and the
  same agents ran in last night's daily job. The first part is checked; the unattended daily run needs this branch
  merged.

### Phase 3: the News & Filings agent (weeks 7 to 9)

- [ ] **Day 1 spike:** four feeds answered and are recorded in `docs/DATA-SOURCES.md`, but no publisher's terms
  could be read, so none is enabled. Reading them and choosing is the open step.
- [x] `news_scout/sources.py`: feed list (`NEWS_FEEDS`), per-feed health, back-off, raw payload stored before parsing.
- [ ] PDF text for announcement attachments.
- [x] Symbol tagging (now also by company name, `universes/company_names.csv`), de-duplication by hash, story
  clustering for news.
- [x] `analysts/news.py`: events become `event.<type>.<direction>:<strength>` with a half-life per type; repeats of
  one story count once.
- [x] Prompts are versioned files (`stocksense_agents/prompts/`); prompt id, version and model saved on every event.
- [x] Model replies are recorded and reused.
- [ ] Gold set: 150 to 200 **real** announcements labelled by hand, then `scripts/run_llm_eval`. Target: precision at
  least 0.85, zero unverified quotes. Needs collected documents first.
- [x] Every event type is shown as "context, not yet scored"; the agent does not move beliefs.
- [ ] Backfill announcement history and fit likelihood ratios once a type has at least 30 past cases.
- [x] Rate limits: a short queue per pass, waits when the provider asks, documents read once, one-company
  documents only.
- [x] The daily workflow collects before the analysts run; a failing collection does not stop the day.
- [x] Checked (4 December): a full pass in a throwaway database with a made-up feed and the real model stored one
  quoted event once and the agent reported it; on the real stack the daily run recorded the news step as skipped
  (no feeds) and a deep analysis showed the news agent as "no data".
- **Done when:** a new announcement for a Nifty 50 stock shows up on its page the same day, as a quoted event, with
  the agent card updated. Not yet: no feed is enabled.

### Phase 4: Fundamental and Flow agents (weeks 7 to 10, overlapping phase 3)

Fundamental:

- [x] Spike: no free source of quarterly results with announcement dates was found that may be collected
  automatically; recorded in `docs/DATA-SOURCES.md`. The agent reads files the owner prepares instead
  (`scripts/import_market_data`). NSE's terms page could not be opened and still needs reading.
- [x] `scouts/fundamentals` (file reader, nothing is fetched), migration `0036_financials.sql`,
  `financials_repo.py`. Each quarter is stored with the date it became public (`published`).
- [x] `analysts/fundamental.py`: code computes year-on-year revenue growth, profit growth, margin change and EPS
  growth and maps them to `fundamental.*` keys with strength buckets. Context only, not yet scored.
- [ ] A two-sentence explanation written by the model from the computed numbers. The summary is composed by code.
- [ ] Backfill several years so likelihood ratios can be fitted. Needs the data.

Flow:

- [x] Spike: the libraries that offer deals and FII/DII figures read the NSE website, so neither was used; the
  agent reads the downloaded files instead.
- [x] `scouts/flows`, migration `0037_flows.sql`, `flows_repo.py`, `analysts/flow.py` with `flow.*` keys. Each
  deals file records the period it covers, so a day without files is never reported as quiet.
- [ ] Check the deal and FII/DII column headings against real downloads.

- **Done when:** all six agents appear on every stock page with a status, and the daily run includes them.
  Seen on 4 December 2026: the daily run stored 300 reports and an on-demand analysis showed all six, with news,
  fundamental and flow saying "no view" because nothing has been collected or imported.

### Phase 5: Skeptic, trust per agent, polish (weeks 11 to 12)

- [x] Skeptic checks added: **single source** (an event backed by one story only is downweighted), **agent
  disagreement** (agents pointing opposite ways is shown, and widens the range), **regime mismatch** (evidence that has
  been unreliable in the current regime is downweighted). Two limits: the wider range for disagreement is shown in the
  on-demand report only, not stored in belief quantiles; single-source is flagged in the report and will reach belief
  weights only once news is scored.
- [x] Wire `skeptic_llm.py` into the deep-analysis report as advisory flags.
- [x] Trust weight per agent and horizon (`belief/reliability.py`); store history; fix the feedback concern (fit from
  unweighted contributions).
- [x] Track record page: per-agent trust over time, reliability diagram, belief against simple baseline on identical
  forecasts.
- [x] Conductor: "analyse X" starts deep analysis; LLM classification fallback for unclear questions; chat can ask
  "what does the news agent say about TCS".
- [x] Ranking: new "agents disagree" list (computed by the gateway from each agent's newest stance). Sentinel: rule
  kind "an agent changed stance".
- [x] UI: price chart with forecast range, loading and error states on every panel, mobile layout, keyboard focus, no
  raw keys shown to users (human labels for every evidence key).
- **Done when:** section 9 quality bar passes. **Not yet met:** the daily run has not gone unattended for 20 sessions,
  and the news, fundamental and flow agents have no data, so the demo's quoted announcement cannot be shown.

### Phase 6: evaluation, documentation, demo (weeks 13 to 14)

- [x] Run the evaluation in section 10; write `docs/RESULTS.md`. Result: negative. No version beats the volatility
  baseline, and at 20 sessions the platform is significantly worse. Only the technical and quant agents could be
  tested, and the test period is not untouched (see the limits in `RESULTS.md`).
- [x] Rewrite `README.md`, `docs/ARCHITECTURE.md`; write `docs/AGENTS.md` (one section per agent: inputs, evidence keys,
  failure modes, measured accuracy where there is any). The old architecture is in `docs/archive/`.
- [x] Demo dataset: `backend/scripts/demo_snapshot` copies the database and `LLM_RECORD_PATH` / `LLM_REPLAY` record and
  replay model replies. It is a snapshot taken on the day, not a committed "recorded week": it holds broker data.
- [ ] Demo script (section 9.3), rehearsed. Written in `docs/DEMO.md`. Walked through once by the assistant on
  4 December (dashboard, stock page, live analysis, chat, track record, offline replay of a chat answer); a timed
  rehearsal by the presenter is still to do. The news-agent steps cannot be shown without collected news.

---

## 9. Quality bar for a good end product

### 9.1 Must be true before you call it finished

| Area | Requirement |
|---|---|
| Never empty | Every page shows real content even when no agent has a strong view |
| Fresh | Data age visible everywhere; daily run unattended for 20 sessions |
| Traceable | Every probability change links to an agent, an evidence item and a source (quote, number or bar) |
| Honest | "No clear view" always says why; no buy or sell wording anywhere; disclaimer on every analysis |
| Resilient | Any one agent or source failing leaves the rest working, and the UI says which is missing |
| Fast | Stock page under 1 second from stored data; deep analysis under 60 seconds; streaming progress within 2 seconds |
| Reproducible | Re-running a past day gives identical beliefs; recorded LLM responses replay the same reports |
| Tested | Contract tests for every agent; existing suite green; frontend tests for agent panel and report page |
| Safe locally | Ports bound to localhost; authentication on; no secrets in logs |
| Clear | A new reader understands the flow from `README.md` in 10 minutes |

### 9.2 Visual and interaction polish

- Human-readable evidence names ("Broke above its 20-day high", not `technical.breakout_20d:strong`).
- Agent cards in a consistent order, with an icon or colour per agent and a short "why".
- Probabilities as a stacked bar plus numbers; ranges in percent and rupees.
- Indian number formatting and IST times (already implemented in `lib/format.ts`).
- Empty, loading and error states designed, not default.

### 9.3 Demo script (5 minutes)

1. Dashboard: 50 stocks live, agent dots, one stock where agents disagree.
2. Open it: the agent panel, the Skeptic's challenge, the quoted announcement in the drawer.
3. Click "Analyse": six agents finish live; the report appears with citations.
4. Ask in chat: "Why is the news agent negative on this?"; the answer cites the filing.
5. Track record: which agents have earned trust, and the calibration chart.
6. Close: the agents produce evidence, code makes the numbers, the Skeptic challenges, and the Auditor keeps everyone
   honest.

---

## 10. Research angle for the capstone

The platform itself is the main deliverable. To make it research as well, measure one question with the data it
produces:

> **Does a team of specialised agents, combined with track-record-based trust and a Skeptic, give better calibrated
> stock-movement probabilities than a single agent or a simple volatility baseline?**

| Compare | How |
|---|---|
| Volatility baseline only | Existing `ewma_normal` |
| Each agent alone | Belief from one agent's evidence |
| All agents, equal trust | Trust weights fixed at 1 |
| All agents, learned trust | The platform |
| All agents, learned trust, no Skeptic | Ablation |

Measure on the **same** stocks, dates and horizons: Brier score, ranked probability score, calibration error and
reliability diagrams. Test differences by trading day (stocks on one day are not independent) with a method that
allows for overlapping horizons (Diebold-Mariano with Newey-West variance, or a block bootstrap by date). Fix the test
period before looking at it, and report negative results too.

Current honest baseline (from the audit, identical forecasts only): the existing two-source belief is not
significantly better than the volatility baseline at 1, 5 or 20 sessions. The new agents are what can change that.

Safeguards to mention: the LLM may already know what happened after old announcements, so score news-agent value on
documents published after the model's training cutoff as well; survivorship (today's Nifty 50 applied to the past);
corporate actions.

---

## 11. Risks

| Risk | Likelihood | Impact | Response |
|---|:-:|:-:|---|
| No usable announcement or results history | Medium | High | Spikes on day 1 of phases 3 and 4; agents can still run forward-only, labelled as "not yet scored" |
| Free LLM tier rate limits | High | Medium | Queue, cache by document hash, universe-only filtering, recorded responses, option of a small local model |
| New agents add no measurable value | Medium | Medium | Still a working platform; report it honestly (section 10) |
| Cleanup breaks something | Medium | Medium | Tag first, one step per commit, full checks each time |
| Laptop asleep at 16:00 | High | Low | Catch-up step (phase 1) |
| Scope creep back to trading or SaaS | Medium | High | Anything outside section 1 goes into a "future work" list |
| Looks like investment advice | Low | Medium | No buy or sell language, disclaimer, Conductor refuses advice questions (already built) |

---

## 12. Open decisions

| # | Question | Default if you do not answer |
|:-:|---|---|
| 1 | Submission date and weekly hours | Plan as written, about 15 weeks |
| 2 | Single user or should others sign up? | Single user (D-A) |
| 3 | Keep live intraday prices? | Yes (D-D) |
| 4 | Drop the `trading.*` database tables later? | Leave them dormant |
| 5 | Nifty 50 or Nifty 100 | Nifty 50, then 100 after phase 5 |
| 6 | Hosted free LLM or local model | Groq free tier, recorded responses |
| 7 | Who helps label the gold set | You, plus a classmate on 20 percent for agreement |

---

## 13. Appendix: facts from the audit

Measured on 3 December 2026, read-only.

| Fact | Value |
|---|---|
| Code size | About 24,800 lines non-test Python, 18,300 lines Python tests, 5,800 lines TypeScript |
| Lint, types | Pass (480 files formatted, 241 files type-checked) |
| Backend tests | 1,030 passed, 1 failed (B1); integration tests not run |
| Frontend tests | 99 passed |
| Daily bars | 14,298 rows, 50 symbols, last session 25 November |
| One-minute bars | About 529,000 rows |
| Documents stored | 0 |
| Evidence rows | About 9,500, all technical or quant; about 5,900 intraday with no effect on beliefs |
| Resolved forecasts | About 52,800 |
| Beliefs today | 171 per horizon, all "no edge" (stale data) |
| Belief vs baseline, identical forecasts, Brier | 1 day 0.4198 vs 0.4234; 5 days 0.4496 vs 0.4469; 20 days 0.5409 vs 0.5186; none significant |
| Fitted tempering | 0.35 at 1 day, 0 at 5 and 20 days (evidence ignored) |
| Highest 5-day re-rating probability ever | 0.40 |
| Trading proposals and orders ever | 0 |
| LLM evaluation (synthetic, 31 documents) | Precision 0.96, recall 0.92, 0 unverified quotes, p95 latency 1.75 s, 34 rate-limit retries |
| Service log size | 11 GB, mostly repeated connection errors |
| Listening ports | 8001 to 8004, 5432, 6379 on all interfaces; `GATEWAY_AUTH_DISABLED=true` |
