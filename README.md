# StockSense

**A multi-agent analysis platform for Indian (NSE) stocks.** A team of specialist agents studies each stock, a Skeptic
challenges what they found, ordinary code turns the findings into probabilities, and an Auditor later checks every one
of those probabilities against what actually happened.

> It places no orders and gives no investment advice. It is a capstone and research project that runs on one computer.

![Dashboard: the Nifty 50 with each agent's view and the outlook for every stock](docs/images/dashboard.png)

## Contents

- [What problem it addresses](#what-problem-it-addresses)
- [The idea in one picture](#the-idea-in-one-picture)
- [Words you need](#words-you-need)
- [A tour of the app](#a-tour-of-the-app)
- [System architecture](#system-architecture)
- [Workflows](#workflows)
- [The agents](#the-agents)
- [How a probability is made](#how-a-probability-is-made)
- [Does it predict better?](#does-it-predict-better)
- [Run it on your computer](#run-it-on-your-computer)
- [Repository layout](#repository-layout)
- [Limits and open work](#limits-and-open-work)

## What problem it addresses

Most stock tips say "this will go up" and never mention how sure they are, why, or how often they were wrong before.
StockSense is built to answer four questions about any Nifty 50 stock:

| Question | How StockSense answers it |
|---|---|
| What might happen? | Probabilities for three outcomes, and an expected price range, over 1, 5 and 20 trading days |
| Why do you say that? | Every finding names its source: a price bar, a quoted sentence, a results row or a deal |
| What is wrong with that view? | A Skeptic lists stale data, missing agents, weak signals and disagreements |
| Have you been right before? | Every forecast is scored once its date arrives, and the record is on screen |

When the evidence is not strong enough, it says **no edge** and explains why.

## The idea in one picture

```mermaid
flowchart TB
    subgraph inputs["1. Information"]
        P["Daily prices"]
        N["Announcements<br/>and news"]
        R["Quarterly results"]
        D["Bulk and block deals"]
    end
    subgraph team["2. Analyst agents"]
        A["Technical · Quant · Regime<br/>News · Fundamental · Flow"]
    end
    subgraph judge["3. Judgement"]
        S["Skeptic<br/>challenges"]
        B["Belief engine<br/>code computes probabilities"]
    end
    subgraph out["4. What you get"]
        U["Dashboard · Stock page<br/>Reports · Chat · Alerts"]
    end
    inputs --> team --> B --> out
    S --> B
    B --> L[("Ledger of every<br/>forecast")]
    L --> AU["Auditor<br/>scores outcomes"]
    AU -- "sets how much each<br/>agent is trusted" --> B

    classDef info fill:#e5e7eb,stroke:#4b5563,color:#111
    classDef agent fill:#bbf7d0,stroke:#15803d,color:#111
    classDef decide fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef result fill:#fde68a,stroke:#b45309,color:#111
    classDef check fill:#fecaca,stroke:#b91c1c,color:#111
    class P,N,R,D info
    class A agent
    class B,L decide
    class U result
    class S,AU check
```

Three rules hold everywhere:

1. **Agents find evidence. They never state probabilities.**
2. **Code makes the numbers.** A language model only reads documents and puts computed facts into sentences, and its
   output is checked.
3. **Everything is scored later.** Nothing is quietly forgotten.

## Words you need

| Word | Plain meaning |
|---|---|
| NSE, Nifty 50 | India's National Stock Exchange, and its index of 50 large companies |
| Session | One trading day |
| Horizon | How far ahead: 1, 5 or 20 sessions |
| Re-rating, range-bound, de-rating | The stock moves clearly up, stays within its usual range, or moves clearly down. "Usual" is measured from its own volatility |
| Volatility | How much a price normally swings |
| Evidence | One sourced finding, such as "broke above its 20-day high" |
| Base rate | How often each outcome happens in general, before looking at any evidence |
| Belief | The probabilities for one stock and horizon after weighing the evidence |
| No edge | The evidence does not justify moving away from the base rate |
| Trust | How much an agent's evidence counts, learned from its past record |
| Calibration | Whether things said to be 70% likely happen about 70% of the time |
| Brier score | A penalty for wrong probabilities. Lower is better |

## A tour of the app

The screenshots are from the running app with data up to 4 December 2026, taken on a Saturday, so the day change reads
zero.

### 1. Dashboard

All 50 stocks at the horizon you choose (picture at the top). Each row shows the last price, six dots (one per analyst
agent), a bar split into re-rating, range-bound and de-rating, how far that is from the base rate, and whether there is
an edge. Stocks whose agents disagree are listed separately.

### 2. Stock page: price and expected range

![Price history with the expected range opening to the right of today](docs/images/stock-price.png)

The shaded fan is the range the price is expected to stay inside 80% of the time. It widens the further ahead you look.

### 3. Stock page: belief and agents

![Probabilities per horizon with reasons, and a card for each agent](docs/images/stock-belief.png)

Each horizon shows its probabilities, range and the reasons for "no edge". Below, each agent has a card with its lean,
a short explanation and its evidence. An agent without data says what is missing.

### 4. Deep analysis

![The steps of a deep analysis completing one by one](docs/images/analysis.png)

Press **Run deep analysis** and watch the agents finish one at a time, followed by the Skeptic, a written report with
numbered citations, and the list of challenges.

### 5. Chat

![A chat answer with numbered citations](docs/images/chat.png)

Ask in plain English: "analyse TCS", "what does the technical agent say about INFY", "compare TCS and INFY". The small
`F1`, `F2` marks point to the facts behind each sentence. Asking whether to buy gets a clear "this is not advice".

### 6. Track record

![Calibration charts and the trust each agent has earned over time](docs/images/track-record.png)

The upper charts compare what was said with what happened; a perfectly calibrated forecast sits on the dashed line. The
lower charts show how much each scoring agent has been trusted over time.

An **Alerts** page also lets you set rules, such as a probability crossing a level or an agent changing its view.

## System architecture

```mermaid
flowchart TB
    U(["You, in a web browser"]) --> W["Web app"]
    W -- "requests" --> GW["Gateway API<br/>sign-in, data, chat"]
    PU["Push<br/>live updates"] --> W
    GW -- "start an analysis" --> WF["Workflows<br/>daily run, deep analysis"]
    WF --> AG["Analysis core<br/>agents, Skeptic, belief, Auditor"]
    GW --> AG
    AG -. "optional" .-> LLM(["Language model"])
    AG --> DB[("Storage<br/>PostgreSQL, Redis, files")]
    BR(["Broker market data"]) -- "daily prices" --> WF
    BR -- "live ticks" --> LP["Live path<br/>tick ingest, stream engine,<br/>intraday technical"]
    LP <--> BUS[("Event stream<br/>Redpanda")]
    BUS --> EV["Event services<br/>belief engine, ranking, Sentinel"]
    EV --> DB
    EV --> PU

    classDef person fill:#fde68a,stroke:#b45309,color:#111
    classDef app fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef core fill:#bbf7d0,stroke:#15803d,color:#111
    classDef data fill:#e9d5ff,stroke:#7e22ce,color:#111
    classDef outside fill:#e5e7eb,stroke:#4b5563,color:#111
    class U person
    class W,GW,PU app
    class WF,AG,LP,EV core
    class DB,BUS data
    class BR,LLM outside
```

### Services and ports

All run on your own machine and listen locally only.

| Service | Port | Job |
|---|---:|---|
| gateway | 8004 | API for the web app: sign-in, dashboard, stocks, analysis, chat, alerts |
| push | 8003 | Sends live updates to the browser over WebSocket |
| workflows | none | Runs the daily cycle and deep analyses (Temporal worker) |
| tick_ingest | 8002 | Receives live ticks from the broker (optional) |
| stream_engine | 8001 | Builds bars and market signals from ticks |
| technical_analyst | 8008 | Turns intraday signals into evidence |
| belief_engine | 8005 | Updates beliefs as evidence arrives |
| ranking | 8006 | Keeps screener lists current |
| sentinel | 8007 | Fires alerts |

| Layer | What it does | Technology |
|---|---|---|
| Web app | Everything you see | React 19, Vite, TypeScript, React Query |
| Edge | API, sign-in, chat, live updates | Python, FastAPI |
| Workflows | Long jobs that must survive a restart | Temporal |
| Agents and belief | The analysis itself | Python packages shared by all services |
| Live path | Turns price ticks into bars and signals during market hours | Python services over Redpanda (Kafka) |
| Storage | History, the append-only ledger, caches, files | PostgreSQL/TimescaleDB, Redis, Redpanda, SeaweedFS |

## Workflows

### The daily run (16:00 IST, weekdays)

The market closes at 15:30. The daily run then does everything, in this order, and records each step. A day missed
because the computer was off is caught up on the next run. Beliefs are formed from the same price signals the Technical
and Quant agents report, produced by shared code, so the two cannot disagree about what happened.

```mermaid
flowchart TD
    T(["Schedule: 16:00 IST"]) --> A["Refresh daily prices<br/>from the broker"]
    A --> B["Collect news and filings<br/>(only from feeds you enable)"]
    B --> C["Issue forecasts<br/>expected ranges for 1, 5, 20 sessions"]
    C --> D["Form beliefs<br/>evidence + trust + Skeptic checks"]
    D --> E["Run all six analyst agents<br/>on all 50 stocks and store reports"]
    E --> F["Resolve forecasts whose date arrived"]
    F --> G["Update calibration and detect drift"]
    G --> H["Write the day's report"]
    H --> I["Sentinel checks alert rules"]
```

### Deep analysis (when you ask)

```mermaid
sequenceDiagram
    actor You
    participant App as Web app
    participant GW as Gateway
    participant WF as Analysis workflow
    participant AG as Six analyst agents
    participant SK as Skeptic
    participant NR as Narrator
    participant DB as Database

    You->>App: Run deep analysis (or "analyse TCS" in chat)
    App->>GW: Start analysis
    GW->>WF: Start workflow
    WF->>DB: Fix the data date
    par all agents at once
        WF->>AG: Study this stock
        AG->>DB: Read only data known by that date
        AG-->>WF: Report with sourced evidence
    end
    WF->>SK: Review the reports
    SK-->>WF: Challenges
    WF->>DB: Read the belief
    WF->>NR: Write it up from numbered facts
    NR-->>WF: Report, or a plain fact list if the check fails
    WF->>SK: Optional model critique of the text
    WF->>DB: Save report
    App-->>You: Progress step by step, then the report
```

If one agent fails, the rest finish and the report is labelled partial.

### Chat

```mermaid
flowchart TD
    Q(["Your question"]) --> C{"Conductor:<br/>what kind, which stock?"}
    C -- "unclear" --> ASK["Asks you to clarify"]
    C -- "analyse TCS" --> W["Starts a deep analysis"]
    C -- "what does the X agent say" --> AV["Shows that agent's stored report<br/>exactly as written"]
    C -- "belief, forecast, evidence,<br/>screener, compare, track record" --> F["Code collects numbered facts"]
    F --> N["Narrator phrases them"]
    N --> V{"Numbers and citations<br/>match the facts?"}
    V -- yes --> OK["Answer"]
    V -- no --> TPL["Plain list of facts instead"]
```

### The live path (during market hours)

```mermaid
flowchart LR
    BR(["Broker ticks"]) --> TI["Tick ingest"] --> SE["Stream engine<br/>bars and signals"]
    SE --> TA["Intraday technical<br/>evidence"] --> BE["Belief engine"]
    BE --> RK["Ranking"]
    BE --> SN["Sentinel"] --> PU["Push"] --> UI(["Your screen"])
    SE --> PU
```

Intraday evidence is shown and traceable, but it does not change probabilities yet: no ratios have been fitted for it.

### Learning from outcomes

```mermaid
flowchart LR
    I["Forecast issued<br/>and frozen"] --> W["Wait for the<br/>target date"]
    W --> S["Score against<br/>the real close"]
    S --> R["Refit: which signals worked,<br/>how much to trust each agent"]
    R --> I
```

A day's belief only ever uses outcomes that were already known that day, so replaying the past gives the same answer.

## The agents

"Agent" here means a component with one job and a fixed contract. Most are plain code. Only three steps ever call a
language model: reading documents, writing sentences, and an optional critique.

### Analyst agents: they produce evidence

| Agent | What it studies | Typical finding | Language model | Moves probabilities | Data today |
|---|---|---|:-:|:-:|---|
| Technical | Trend, breakouts, gaps, volume | "Broke above its 20-day high" | no | yes | available |
| Quant | Volatility and price range | "Volatility rose well above normal" | no | yes | available |
| Regime | Whether the whole market is calm or volatile | "The market turned volatile" | no | no, context | available |
| News & Filings | Company announcements and news | An event with the words quoted from the document | to read documents | no, context | needs a news feed |
| Fundamental | Latest quarter against the same quarter a year ago | "Profit grew strongly" | no | no, context | needs imported files |
| Flow | Large bulk and block deals | "Net buying in large deals" | no | no, context | needs imported files |

"Context" means the finding is shown to you but does not change the numbers, because there is not yet enough history
to measure what it is worth.

### Supporting agents: they route, challenge, explain and check

| Agent | Job | Language model |
|---|---|---|
| Conductor | Works out what a chat question asks and about which stock; asks when unsure | only to pick a question type when no keyword matches |
| Event Analyst | Pulls events out of documents; rejects any quote not found in the text | yes |
| Skeptic | Lowers weight, widens ranges, blocks stale beliefs and lists challenges. It can never raise confidence | only for an advisory critique of report text |
| Belief engine | Combines evidence into probabilities | no |
| Narrator | Turns numbered facts into sentences; rejected if it adds a number or trade wording | yes, with a plain fallback |
| Auditor | Scores forecasts, fits signal ratios and trust, runs the evaluation | no |
| Sentinel | Raises alerts when a rule you set is met | no |

### Where each agent is used

| Agent | Daily run | Deep analysis | Chat | Live path | Screens that show it |
|---|:-:|:-:|:-:|:-:|---|
| Technical | ● | ● | ● | ● | Dashboard dots, stock page, analysis |
| Quant | ● | ● | ● | | Dashboard dots, stock page, analysis |
| Regime | ● | ● | ● | | Stock page, analysis |
| News & Filings | ● | ● | ● | | Stock page, analysis |
| Fundamental | ● | ● | ● | | Stock page, analysis |
| Flow | ● | ● | ● | | Stock page, analysis |
| Conductor | | | ● | | Chat |
| Event Analyst | ● | | | | News agent's quoted events |
| Skeptic | ● | ● | | ● | Stock page challenges, analysis, disagreement list |
| Belief engine | ● | read | read | ● | Dashboard, stock page |
| Narrator | | ● | ● | | Analysis report, chat answers |
| Auditor | ● | | read | | Track record |
| Sentinel | ● | | | ● | Alerts |

### Where each agent lives in the code

Paths are under `backend/`.

| Agent | Code | Called from |
|---|---|---|
| Six analysts | `packages/agents/src/stocksense_agents/analysts/` | `services/auditor/.../agents_job.py` (daily), `workflows/.../activities.py` (deep analysis), `services/gateway/.../routers/agents.py` and `chat.py` |
| Intraday technical | `services/technical_analyst/` | consumes market signals during the day |
| Conductor | `packages/agents/.../conductor.py` | `services/gateway/.../routers/chat.py` |
| Event Analyst | `packages/agents/.../event_analyst.py`, `quotes.py` | `services/scouts/news/` |
| Skeptic | `packages/agents/.../skeptic.py` (weighting), `review.py` (report), `skeptic_llm.py` (critique) | `services/auditor/.../beliefs.py`, `services/belief_engine/`, `workflows/.../activities.py` |
| Belief engine | `packages/belief/`, `services/belief_engine/` | daily run and live path |
| Narrator | `packages/agents/.../narrator.py`, `facts.py`, `numbers.py` | chat router and deep analysis |
| Auditor | `services/auditor/`, `packages/quant/` | daily run, `scripts/run_evaluation` |
| Sentinel | `services/sentinel/`, `services/auditor/.../sentinel_job.py` | live path and daily run |

Inputs, evidence names and failure modes for each agent are in [`docs/AGENTS.md`](docs/AGENTS.md).

## How a probability is made

```mermaid
flowchart TD
    A["Start from the base rate<br/>how often each outcome happens"] --> B["For each piece of evidence:<br/>how much more often did this come before each outcome?"]
    B --> C["Scale it by<br/>trust in the agent × age of the evidence × repeats counted once × Skeptic factor"]
    C --> D["Scale all of it by how much evidence has<br/>helped on past data (can be zero)"]
    D --> E["Probabilities that add to 100%"]
    E --> F{"Moved far enough from the base rate,<br/>by an amount that paid off before?"}
    F -- yes --> G["Edge"]
    F -- no --> H["No edge, with the reason"]
```

In symbols:

```
log score(outcome) = log base rate(outcome) + tau × Σ weight(i) × log ratio(evidence i, outcome)
probabilities      = softmax(log score)
```

An example from the app: SBIN over 5 sessions shows 14% re-rating, 72% range-bound and 13% de-rating, marked **no
edge** because "evidence has no out-of-sample value at horizon 5; the belief is the base rate". The agents found
things, but on past data findings like these had not helped, so the numbers were not moved.

## Does it predict better?

**Not so far.** From June to December 2026, on the 50 stocks:

| Horizon | Platform compared with a simple volatility model | Verdict |
|---|---|---|
| 1 session | slightly better | not statistically significant |
| 5 sessions | slightly worse | not statistically significant |
| 20 sessions | worse | significant |

Only the technical and quant agents could be tested, because the other agents do not move probabilities yet. What the
project demonstrates is traceable analysis and honest measurement. Numbers, method and limits are in
[`docs/RESULTS.md`](docs/RESULTS.md).

## Run it on your computer

### What you need

| Tool | Used for |
|---|---|
| Python 3.11+ and [uv](https://docs.astral.sh/uv/) | Backend |
| Node.js | Web app |
| Docker with Compose | Database, event stream, workflow server |
| Broker API credentials | Market data |
| An OpenAI-compatible model endpoint (optional) | Written answers; free tiers and local models work |

### First start

Copy the settings file, then fill in the broker credentials, a login password (`GATEWAY_LOGIN_PASSWORD`) and,
optionally, `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL`. Never commit `.env`.

```bash
cp .env.example .env
```

Install the backend:

```bash
make setup
```

Start the containers, prepare the database and start the services:

```bash
make run
```

Publish the list of 50 stocks:

```bash
backend/scripts/seed_universe
```

Install and start the web app, then open <http://localhost:5173>:

```bash
make fe-install
```

```bash
make fe-dev
```

Load a year of price history from your broker, from the `backend/` folder:

```bash
uv run python -m stocksense_price_scout.main
```

Register the daily 16:00 IST run:

```bash
backend/scripts/temporal_schedule
```

After that, replay past days so the beliefs have outcomes to learn from, with
`backend/scripts/run_eod --backfill-from <date> --backfill-to <date>`.

### Everyday commands

| Command | Does |
|---|---|
| `make run` | Start everything |
| `make status` | Show service health |
| `make stop` | Stop the services |
| `make down` | Stop the containers |
| `make check` | Lint, type checks and all tests |
| `backend/scripts/run_eod` | Run the daily cycle by hand |
| `backend/scripts/run_evaluation` | Reproduce the research results |
| `backend/scripts/import_market_data` | Import results and deal files |

### Giving the other agents data

| Agent | What to do |
|---|---|
| News & Filings | Read a publisher's terms, then set `NEWS_FEEDS` in `.env` |
| Fundamental | Import quarterly results files |
| Flow | Import bulk, block and institutional files |

Formats and the feeds that were checked are in [`docs/DATA-SOURCES.md`](docs/DATA-SOURCES.md). To show the app without
a network, follow [`docs/DEMO.md`](docs/DEMO.md).

### If something looks wrong

| Symptom | Likely cause and fix |
|---|---|
| Pages stay empty or show errors | Containers are stopped: run `make run` |
| The top bar shows data days behind | The daily run did not happen: check that the services are running and the broker credentials work. The next run catches up |
| Answers are plain fact lists | No model endpoint is set or it cannot be reached |
| An agent says "No view" | It has no data; see the table above |

More in [`docs/runbooks/`](docs/runbooks/).

## Repository layout

```
StockSense-AI/
├── backend/
│   ├── packages/      shared libraries: agents, belief, quant, data access, security
│   ├── services/      running services: gateway, belief engine, auditor, sentinel, live path
│   ├── workflows/     daily run and deep analysis
│   ├── migrations/    database schema
│   ├── scripts/       operator commands
│   └── replay/        replay, fitted models, reports
├── frontend/          web app
├── infra/             Docker Compose and monitoring
└── docs/              architecture, agents, results, plan, API, decisions
```

| To learn about | Read |
|---|---|
| The design in detail | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Each agent | [`docs/AGENTS.md`](docs/AGENTS.md) |
| The research results | [`docs/RESULTS.md`](docs/RESULTS.md) |
| The HTTP API | [`docs/API.md`](docs/API.md) |
| Why decisions were made | [`docs/adr/`](docs/adr/) |
| The build plan and what is open | [`docs/MULTI-AGENT-PLATFORM-PLAN.md`](docs/MULTI-AGENT-PLATFORM-PLAN.md) |
| How to contribute | [`CONTRIBUTING.md`](CONTRIBUTING.md) |

## Limits and open work

- One user, run locally. No trading and no investment advice.
- Today's Nifty 50 members are applied to past data.
- News, fundamental and flow agents have no data until you provide it, and their value is unmeasured.
- A stock with an unadjusted split or bonus shows a far too wide range until the price history is corrected.
- The daily run has not yet been observed running unattended for 20 sessions.
- Broker data terms and each news publisher's terms are yours to check.
