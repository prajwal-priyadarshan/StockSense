<div align="center">

# <img src="docs/images/icons/logo.svg" width="34" height="34" alt=""> StockSense

### A team of AI agents that analyses Indian stocks, argues with itself, and keeps score

**Evidence with sources** &nbsp;•&nbsp; **Numbers made by code** &nbsp;•&nbsp; **A built-in Skeptic** &nbsp;•&nbsp; **Every forecast scored**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Temporal](https://img.shields.io/badge/Temporal-000000?style=for-the-badge&logo=temporal&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

> **No orders. No investment advice.** 

<img src="docs/images/dashboard.png" alt="Dashboard: the Nifty 50 with each agent's view and the outlook for every stock" width="900">

</div>

---

## <img src="docs/images/icons/contents.svg" width="22" height="22" alt="">&nbsp; Contents

| | Section | | Section |
|:-:|---|:-:|---|
| <img src="docs/images/icons/stack.svg" width="18" height="18" alt=""> | [Tech stack](#tech-stack) | <img src="docs/images/icons/agents.svg" width="18" height="18" alt=""> | [The agents](#agents) |
| <img src="docs/images/icons/target.svg" width="18" height="18" alt=""> | [What it is](#what) | <img src="docs/images/icons/maths.svg" width="18" height="18" alt=""> | [The maths, step by step](#maths) |
| <img src="docs/images/icons/idea.svg" width="18" height="18" alt=""> | [The idea](#idea) | <img src="docs/images/icons/data.svg" width="18" height="18" alt=""> | [Data model and events](#data) |
| <img src="docs/images/icons/words.svg" width="18" height="18" alt=""> | [Words you need](#words) | <img src="docs/images/icons/results.svg" width="18" height="18" alt=""> | [Results](#results) |
| <img src="docs/images/icons/tour.svg" width="18" height="18" alt=""> | [App tour](#tour) | <img src="docs/images/icons/quality.svg" width="18" height="18" alt=""> | [Safety, testing and quality](#quality) |
| <img src="docs/images/icons/architecture.svg" width="18" height="18" alt=""> | [Architecture](#architecture) | <img src="docs/images/icons/run.svg" width="18" height="18" alt=""> | [Run it](#run) |
| <img src="docs/images/icons/workflows.svg" width="18" height="18" alt=""> | [Workflows in detail](#workflows) | <img src="docs/images/icons/recap.svg" width="18" height="18" alt=""> | [Quick recap](#recap) |
| | | <img src="docs/images/icons/limits.svg" width="18" height="18" alt=""> | [Limits and open work](#limits) |

---

<a id="tech-stack"></a>
## <img src="docs/images/icons/stack.svg" width="22" height="22" alt="">&nbsp; Tech stack

### Frontend

![React](https://img.shields.io/badge/React_19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![React Query](https://img.shields.io/badge/React_Query-FF4154?logo=reactquery&logoColor=white)
![React Router](https://img.shields.io/badge/React_Router-CA4245?logo=reactrouter&logoColor=white)

### Backend

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white)
![uv](https://img.shields.io/badge/uv_workspace-DE5FE9?logo=uv&logoColor=white)
![JWT](https://img.shields.io/badge/JWT_sign--in-000000?logo=jsonwebtokens&logoColor=white)

### Maths and modelling

![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![arch](https://img.shields.io/badge/arch_(GARCH)-555555)
![hmmlearn](https://img.shields.io/badge/hmmlearn_(regimes)-555555)

### Data and messaging

![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?logo=postgresql&logoColor=white)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-FDB515?logo=timescale&logoColor=black)
![Redis](https://img.shields.io/badge/Redis-DC382D?logo=redis&logoColor=white)
![Redpanda](https://img.shields.io/badge/Redpanda_(Kafka_API)-231F20?logo=apachekafka&logoColor=white)
![SeaweedFS](https://img.shields.io/badge/SeaweedFS_(files)-2E7D32)
![Temporal](https://img.shields.io/badge/Temporal-000000?logo=temporal&logoColor=white)

### Operations and quality

![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)
![Vitest](https://img.shields.io/badge/Vitest-6E9F18?logo=vitest&logoColor=white)
![Ruff](https://img.shields.io/badge/Ruff-D7FF64?logo=ruff&logoColor=black)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white)
![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-000000?logo=opentelemetry&logoColor=white)
![Vercel](https://img.shields.io/badge/Vercel_(web_build)-000000?logo=vercel&logoColor=white)

### Why each one is here

| Technology | What it does in StockSense | Why it was a fit |
|---|---|---|
| React, TypeScript, Vite | The web app | Typed screens; API types are generated from the backend |
| React Query | Fetches and caches API data | Loading, error and refresh states handled consistently |
| Python, FastAPI | Every service and the API | One language for services and statistics |
| uv workspace | Many Python packages in one repository | Shared code without copy and paste |
| Temporal | Daily run and deep analysis | A long job resumes after a crash and shows each step |
| PostgreSQL + TimescaleDB | Prices, evidence, forecasts, ledger | SQL plus efficient time series |
| Redis | Latest quotes, screener lists, live alerts | Fast reads |
| Redpanda | Events between services | Kafka-compatible and light on a laptop |
| SeaweedFS | File storage for tick archives | Free, S3-compatible |
| Docker Compose | Starts all infrastructure | One command on any machine |
| Any OpenAI-compatible model | Reads documents, phrases answers | Optional; free tiers and local models work |

---

<a id="what"></a>
## <img src="docs/images/icons/target.svg" width="22" height="22" alt="">&nbsp; What it is

Most stock tips say "this will go up" and never mention how sure they are, why, or how often they were wrong before.
StockSense answers four questions about any Nifty 50 stock:

| Question | Answer you get |
|---|---|
| **What might happen?** | Probabilities of three outcomes and an expected price range for 1, 5 and 20 trading days |
| **Why?** | Findings from analyst agents, each naming a price bar, a quoted sentence, a results row or a deal |
| **What is wrong with that view?** | Skeptic challenges: stale data, missing agents, weak signals, disagreement |
| **Were you right before?** | A scored record of past forecasts |

When the evidence is not strong enough, it says **no edge** and explains why.

---

<a id="idea"></a>
## <img src="docs/images/icons/idea.svg" width="22" height="22" alt="">&nbsp; The idea

```mermaid
%%{init: {"themeVariables": {"fontFamily": "Arial, Helvetica, sans-serif", "fontSize": "18px"}, "flowchart": {"padding": 36, "nodeSpacing": 60, "rankSpacing": 70, "htmlLabels": true}}}%%
flowchart TB
    A["1. Collect<br/>prices, filings,<br/>results, deals"]
    B["2. Analyst agents<br/>find evidence,<br/>each with a source"]
    C["3. Skeptic<br/>challenges<br/>weak evidence"]
    D["4. Belief engine<br/>code turns evidence<br/>into probabilities"]
    E["5. You<br/>dashboard, reports,<br/>chat, alerts"]
    F["6. Auditor<br/>scores each forecast<br/>when its date arrives"]
    A --> B --> C --> D --> E
    D --> F
    F -- "learns trust<br/>in each agent" --> D

    classDef collect fill:#e5e7eb,stroke:#4b5563,color:#111
    classDef agent fill:#bbf7d0,stroke:#15803d,color:#111
    classDef check fill:#fecaca,stroke:#b91c1c,color:#111
    classDef math fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef you fill:#fde68a,stroke:#b45309,color:#111
    class A collect
    class B agent
    class C,F check
    class D math
    class E you
```

### Three rules that never bend

| | Rule | Meaning |
|:-:|---|---|
| 1 | **Agents find evidence, never probabilities** | No agent can simply declare "70% chance" |
| 2 | **Code makes every number** | A language model only reads text and writes sentences, and is checked |
| 3 | **Everything is scored later** | Forecasts are written to an append-only ledger and judged against real prices |

---

<a id="words"></a>
## <img src="docs/images/icons/words.svg" width="22" height="22" alt="">&nbsp; Words you need

| Word | Plain meaning |
|---|---|
| NSE, Nifty 50 | India's National Stock Exchange, and its index of 50 large companies |
| Session | One trading day |
| Horizon | How far ahead: 1, 5 or 20 sessions |
| Re-rating | The price rises by more than its usual swing |
| Range-bound | The price stays within its usual swing |
| De-rating | The price falls by more than its usual swing |
| Volatility | How much a price normally swings |
| Evidence | One sourced finding, such as "broke above its 20-day high" |
| Base rate | How often each outcome happens before looking at any evidence |
| Likelihood ratio (LR) | How much more often a signal came before an outcome than average |
| Belief | The probabilities for one stock and horizon after weighing evidence |
| No edge | The evidence does not justify moving away from the base rate |
| Trust | How much an agent's evidence counts, learned from its record |
| Calibration | Whether things called 70% likely happen about 70% of the time |
| Brier score | A penalty for wrong probabilities. Lower is better |
| Half-life | The time after which a piece of evidence counts half as much |

---

<a id="tour"></a>
## <img src="docs/images/icons/tour.svg" width="22" height="22" alt="">&nbsp; App tour

Screenshots from the running app with data up to 4 December 2026, taken on a Saturday, so the day change reads zero.

### 1. Dashboard

The picture at the top. One row per stock:

| Column | Shows |
|---|---|
| Last, Change | Latest price and day change |
| Agents | One dot per analyst agent: its lean |
| View bar | Re-rating / range-bound / de-rating |
| Move | How far the belief is from the base rate, in points |
| Status | Edge or no edge |

### 2. Price and expected range

![Price history with the expected range opening to the right of today](docs/images/stock-price.png)

The shaded **fan** is where the price is expected to stay 80% of the time. It widens the further ahead you look.

### 3. Belief and agent cards

![Probabilities per horizon with reasons, and a card for each agent](docs/images/stock-belief.png)

Each horizon lists probabilities, range and the reasons for "no edge". Each agent card shows its lean, a short
explanation and clickable evidence. An agent without data says exactly what is missing.

### 4. Deep analysis

![The steps of a deep analysis completing one by one](docs/images/analysis.png)

Press **Run deep analysis**: agents finish one by one, then the Skeptic, a written report with numbered citations and
the list of challenges.

### 5. Chat

![A chat answer with numbered citations](docs/images/chat.png)

Try `analyse TCS`, `what does the technical agent say about INFY`, `compare TCS and INFY`. The `F1`, `F2` marks point
to the facts behind each sentence.

### 6. Track record

![Calibration charts and the trust each agent has earned over time](docs/images/track-record.png)

Top: said against happened (the dashed line is perfect). Bottom: how much each scoring agent has been trusted over
time. A separate **Alerts** page holds your rules and notifications.

---

<a id="architecture"></a>
## <img src="docs/images/icons/architecture.svg" width="22" height="22" alt="">&nbsp; Architecture

### The layers

Read it from top to bottom: each layer talks mainly to the one below it.

```mermaid
flowchart TB
    subgraph L1["LAYER 1 · You"]
        UI["Web app<br/>React + TypeScript"]
    end
    subgraph L2["LAYER 2 · Front door"]
        GW["Gateway API :8004"]
        PU["Push :8003"]
    end
    subgraph L3["LAYER 3 · Processing"]
        WF["Workflows<br/>daily run · deep analysis"]
        EV["Event services<br/>belief · ranking · sentinel"]
        LV["Live path<br/>ticks · bars · signals"]
    end
    subgraph L4["LAYER 4 · Shared brain (Python packages)"]
        CORE["agents · belief · quant"]
    end
    subgraph L5["LAYER 5 · Storage"]
        DB[("PostgreSQL<br/>+ TimescaleDB")]
        RD[("Redis")]
        KF[("Redpanda")]
        FS[("SeaweedFS")]
    end

    L1 --> L2
    L2 --> L3
    L3 --> L4
    L4 --> L5

    classDef you fill:#fde68a,stroke:#b45309,color:#111
    classDef door fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef work fill:#bbf7d0,stroke:#15803d,color:#111
    classDef brain fill:#fecaca,stroke:#b91c1c,color:#111
    classDef store fill:#e9d5ff,stroke:#7e22ce,color:#111
    class UI you
    class GW,PU door
    class WF,EV,LV work
    class CORE brain
    class DB,RD,KF,FS store
```

**Colours:** yellow is you, blue the front door, green processing, red the shared brain, purple storage.

### The outside world

Only two things come from outside your computer.

```mermaid
flowchart LR
    BR["Broker API<br/>prices and ticks"] --> SS["StockSense<br/>on your computer"]
    SS <--> LLM["Language model<br/>optional"]
    FD["News feeds<br/>only ones you enable"] --> SS
    FL["Files you import<br/>results and deals"] --> SS

    classDef out fill:#e5e7eb,stroke:#4b5563,color:#111
    classDef me fill:#bbf7d0,stroke:#15803d,color:#111
    class BR,LLM,FD,FL out
    class SS me
```

### Services and ports

| Service | Port | Reads | Produces |
|---|---:|---|---|
| `gateway` | 8004 | Database, Redis | API for the web app: sign-in, dashboard, stocks, analysis, chat, alerts |
| `push` | 8003 | Redis | Live updates over WebSocket |
| `workflows` | – | Temporal tasks | Daily run and deep analyses |
| `tick_ingest` | 8002 | Broker ticks (optional) | `market.ticks`, tick archive |
| `stream_engine` | 8001 | `market.ticks` | Bars and `market.signals` |
| `technical_analyst` | 8008 | `market.signals` | `evidence.created` |
| `belief_engine` | 8005 | `evidence.created`, `challenge.raised`, `reliability.updated` | `belief.updated` |
| `ranking` | 8006 | `belief.updated` | Screener lists |
| `sentinel` | 8007 | `belief.updated` | Alerts |

Everything listens on your own machine only.

---

<a id="workflows"></a>
## <img src="docs/images/icons/workflows.svg" width="22" height="22" alt="">&nbsp; Workflows in detail

### Workflow A: the daily run (16:00 IST, weekdays)

This is the heartbeat of the system. The market closes at 15:30; the run starts at 16:00.

**Phase 1 · Gather**

```mermaid
flowchart LR
    S(["16:00 IST"]) --> A["① Refresh<br/>daily prices"] --> B["② Collect<br/>news and filings"]
    classDef g fill:#e5e7eb,stroke:#4b5563,color:#111
    class S,A,B g
```

**Phase 2 · Think**

```mermaid
flowchart LR
    C["③ Issue<br/>forecasts"] --> D["④ Form<br/>beliefs"] --> E["⑤ Run six<br/>analyst agents"]
    classDef t fill:#bbf7d0,stroke:#15803d,color:#111
    class C,D,E t
```

**Phase 3 · Check and tell**

```mermaid
flowchart LR
    F["⑥ Resolve due<br/>forecasts"] --> G["⑦ Update<br/>calibration"] --> H["⑧ Write<br/>report"] --> I["⑨ Run<br/>alerts"]
    classDef c fill:#bfdbfe,stroke:#1d4ed8,color:#111
    class F,G,H,I c
```

| Step | What happens | Reads | Writes |
|:-:|---|---|---|
| ① | Download today's daily bar for all 50 stocks. If the broker has not published it yet, retry later. On holidays it only heals missed days | Broker | `market.bars_1d` |
| ② | Read the enabled feeds, store documents, extract events with verified quotes | Feeds, model | `docs.*` |
| ③ | For each stock and horizon, estimate volatility and the expected range, then freeze it | Bars | `ledger.forecasts` |
| ④ | Detect price signals, fit ratios and trust on outcomes known so far, apply Skeptic checks, compute probabilities | Bars, past outcomes | `ledger.evidence`, `ledger.belief_versions`, `ledger.challenges` |
| ⑤ | Each analyst writes a report per stock | Bars, documents, results, deals | `ledger.agent_reports` |
| ⑥ | Compare forecasts whose target date arrived with the real close | Bars | `ledger.forecasts` |
| ⑦ | Measure how often stated ranges held and flag drift | Resolved forecasts | calibration events |
| ⑧ | Save a readable report of the run | Run summary | `backend/replay/reports/` |
| ⑨ | Check alert rules against new beliefs and agent stances | Beliefs, rules | `ledger.alerts` |

Each step is recorded in `ledger.pipeline_runs`. Missed days are caught up. Re-running a step writes nothing twice.
Beliefs use the same price signals the Technical and Quant agents report, from shared code, so the two cannot disagree
about what happened.

### Workflow B: deep analysis (when you ask)

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant GW as Gateway
    participant WF as Workflow
    participant AG as Six analysts
    participant SK as Skeptic
    participant NR as Narrator
    participant DB as Database

    You->>GW: Analyse this stock
    GW->>WF: Start workflow
    WF->>DB: Fix the data date
    WF->>AG: Run all six at once
    AG->>DB: Read only what was known by that date
    AG-->>WF: Six reports with evidence
    WF->>SK: Review the reports
    SK-->>WF: Challenges
    WF->>DB: Read the stored belief
    WF->>NR: Numbered facts
    NR-->>WF: Checked report or fact list
    WF->>SK: Model critique of the text
    WF->>DB: Save the report
    GW-->>You: Progress, then the report
```

| Step | Detail |
|---|---|
| Fix the data date | Every agent sees the same snapshot |
| Agents in parallel | A crashed agent is marked `failed`; one without data is `no_data`; the report is labelled partial |
| Skeptic review | Stale data, missing agents, disagreement, single-document claims, no edge. It changes no probability here |
| Narrator | Receives facts `[F1]`, `[F2]`… and may only phrase them |
| Critique | Only when a model wrote the text; advisory notes only |
| Repeat requests | One analysis per stock, horizon and day; asking again returns it |

### Workflow C: a chat question

```mermaid
flowchart TB
    Q(["Your question"]) --> C{"Conductor<br/>What kind? Which stock?"}
    C -- "not clear" --> ASK["Asks you"]
    C -- "analyse" --> W["Starts deep analysis"]
    C -- "one agent" --> AV["Shows its stored report"]
    C -- "anything else" --> F["Code gathers facts"]
    F --> N["Narrator writes"]
    N --> V{"Numbers and<br/>citations correct?"}
    V -- "yes" --> OK["Answer"]
    V -- "no" --> TPL["Plain fact list"]

    classDef q fill:#fde68a,stroke:#b45309,color:#111
    classDef d fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef ok fill:#bbf7d0,stroke:#15803d,color:#111
    classDef no fill:#fecaca,stroke:#b91c1c,color:#111
    class Q q
    class C,V d
    class W,AV,F,N,OK ok
    class ASK,TPL no
```

| Question type | Example |
|---|---|
| belief | "what is the outlook for TCS" |
| forecast | "price range for INFY in 20 days" |
| evidence | "why is SBIN leaning up" |
| screener | "which stocks stand out" |
| compare | "compare TCS and INFY" (up to 5) |
| calibration | "how accurate has the model been" |
| analyse | "analyse TCS" |
| agent | "what does the news agent say about TCS" |

The horizon is 5 sessions unless you name 1 or 20. "Should I buy?" gets the belief plus a clear "this is not advice".

### Workflow D: the live path (market hours)

```mermaid
flowchart TB
    A["① Broker sends a tick"] --> B["② Tick ingest cleans it"]
    B --> C["③ Stream engine builds bars and signals"]
    C --> D["④ Technical analyst makes evidence"]
    D --> E["⑤ Belief engine updates"]
    E --> F["⑥ Ranking refreshes lists"]
    E --> G["⑦ Sentinel checks rules"]
    G --> H["⑧ Push to your screen"]

    classDef inp fill:#e5e7eb,stroke:#4b5563,color:#111
    classDef work fill:#bbf7d0,stroke:#15803d,color:#111
    classDef out fill:#fde68a,stroke:#b45309,color:#111
    class A,B,C inp
    class D,E work
    class F,G,H out
```

ℹIntraday evidence is visible and traceable but does **not** move probabilities yet, because no ratios have been
fitted for it.

### Workflow E: the learning loop

```mermaid
flowchart LR
    A["Freeze a forecast"] --> B["Wait for its date"] --> C["Score it"] --> D["Refit ratios,<br/>trust and tau"] --> A
```

**No peeking:** a day's belief uses only outcomes already known that day, so replaying history gives identical
results.

---

<a id="agents"></a>
## <img src="docs/images/icons/agents.svg" width="22" height="22" alt="">&nbsp; The agents

### Meet the team

| Agent | One-line job | Uses a language model | Moves probabilities | Data today |
|---|---|:-:|:-:|:-:|
| **Technical** | Reads trend, breakouts, gaps, volume | No | Yes | Ready |
| **Quant** | Measures volatility and price range | No | Yes | Ready |
| **Regime** | Says whether the market is calm or volatile | No | Context | Ready |
| **News & Filings** | Reads announcements and quotes them | To read | Context | Needs a feed |
| **Fundamental** | Compares quarterly results year on year | No | Context | Needs files |
| **Flow** | Watches bulk and block deals | No | Context | Needs files |
| **Conductor** | Routes your chat question | Only as a fallback | No | Ready |
| **Event Analyst** | Extracts events from documents | Yes | No | Needs a feed |
| **Skeptic** | Challenges evidence | Advisory critique | Only lowers | Ready |
| **Belief engine** | Computes probabilities | No | Yes | Ready |
| **Narrator** | Writes facts as sentences | Yes with fallback | No | Ready |
| **Auditor** | Scores forecasts and fits trust | No | Sets trust | Ready |
| **Sentinel** | Raises alerts | No | No | Ready |

**Context** means shown to you but not counted, because there is not yet enough history to measure its worth.

### Where each agent is used

| Agent | Daily | Analysis | Chat | Live | Where you see it |
|---|:-:|:-:|:-:|:-:|---|
| Technical | Yes | Yes | Yes | Yes | Dashboard dots, stock page, analysis |
| Quant | Yes | Yes | Yes | | Dashboard dots, stock page, analysis |
| Regime | Yes | Yes | Yes | | Stock page, analysis |
| News & Filings | Yes | Yes | Yes | | Stock page, analysis |
| Fundamental | Yes | Yes | Yes | | Stock page, analysis |
| Flow | Yes | Yes | Yes | | Stock page, analysis |
| Conductor | | | Yes | | Chat |
| Event Analyst | Yes | | | | Quoted events |
| Skeptic | Yes | Yes | | Yes | Challenges, disagreement list |
| Belief engine | Yes | reads | reads | Yes | Dashboard, stock page |
| Narrator | | Yes | Yes | | Reports, answers |
| Auditor | Yes | | reads | | Track record |
| Sentinel | Yes | | | Yes | Alerts |

### Agent by agent

Click to open each one.

<details>
<summary><b>Technical Analyst</b>: price action</summary>

An event fires only when something **changes** (a breakout starts), so a lasting state is not counted again each day.
Needs at least 130 sessions of history.

| Evidence | Fires when | Strong when | Half-life |
|---|---|---|---:|
| `breakout_20d` / `breakdown_20d` | Close above or below the previous 20 sessions' range | 1% or more beyond it | 3 |
| `cross_up` / `cross_down` | 20-day average crosses the 50-day average | Gap of 2% or more | 10 |
| `volume_spike` | Volume 1.5 times its 20-day average | 2 times | 2 |
| `gap_up` / `gap_down` | Opens 1% or more from the previous close | 2% or more | 1 |

Code: `backend/packages/agents/.../analysts/technical.py`, `backend/packages/belief/.../evidence.py`
</details>

<details>
<summary><b>Quant Analyst</b>: volatility and range</summary>

Compares 20-session volatility with the 120-session level. It takes no side, so its lean is always neutral.

| Evidence | Ratio of recent to usual volatility | Half-life |
|---|---|---:|
| `vol_regime_high` | 1.2 or more (strong from 1.5) | 10 |
| `vol_regime_low` | 0.85 or less (strong at 0.7) | 10 |

Code: `analysts/quant.py`, `backend/packages/quant/`
</details>

<details>
<summary><b>Regime Analyst</b>: market mood</summary>

A two-state hidden Markov model on the average daily return of the 50 stocks and its 20-session volatility. States are
named calm and volatile relative to the stored history. It is not counted in probabilities because the market changes
regime only a few times and every stock changes together. The Skeptic does use it.

Code: `analysts/regime.py`, `quant/market_regime.py`
</details>

<details>
<summary><b>News &amp; Filings Analyst</b> and <b>Event Analyst</b></summary>

1. A scout downloads documents from feeds you enable.
2. The Event Analyst asks the model to propose events (earnings, guidance, order win, regulatory action, management
   change, pledge change, merger, rating change, litigation, other).
3. Each event must carry words **quoted exactly** from the document, or it is rejected.
4. The News Analyst reports them; the same story from several outlets counts once.

Code: `event_analyst.py`, `quotes.py`, `analysts/news.py`, `backend/services/scouts/news/`
</details>

<details>
<summary><b>Fundamental Analyst</b>: results</summary>

Compares the latest quarter with the **same quarter a year earlier** on the same basis (consolidated or standalone).

| Measure | Weak from | Strong from |
|---|---:|---:|
| Revenue growth | 5% | 15% |
| Profit growth | 10% | 25% |
| Per-share earnings growth | 10% | 25% |
| Margin change | 1 point | 3 points |

Half-life 20 sessions; results older than 135 days are stale. Code: `analysts/fundamental.py`
</details>

<details>
<summary><b>Flow Analyst</b>: big deals</summary>

Nets bulk and block deals over 10 sessions (bought minus sold) and compares with usual volume: weak from 1%, strong
from 5%. Half-life 5 sessions. Market-wide institutional figures are shown as background only.

Code: `analysts/flow.py`
</details>

<details>
<summary><b>Skeptic</b>: every check</summary>

| Check | Trigger | Effect |
|---|---|---|
| Staleness | Latest price more than 4 calendar days old | Blocks |
| Look-ahead | Evidence dated after the belief | Blocks |
| Concentration | One cluster carries over 60% of the weight | ×0.7 |
| Thin sample | Signal seen fewer than 100 times | ×0.5 |
| Regime mismatch | Signal has not worked in today's regime (from 5 Dec 2026) | ×0.5 |
| Single source | Event reported by one outlet | ×0.7 |
| Conflict | Strong bullish and bearish signals together | range ×1.3 |
| Sensitivity | One signal decides the lean (from 17 Nov 2026) | range ×1.25 |

It can never raise confidence. Code: `skeptic.py`, `review.py`, `skeptic_llm.py`
</details>

<details>
<summary><b>Narrator</b> and <b>Conductor</b></summary>

**Narrator:** gets numbered facts; its answer is rejected if it contains a number not in the facts, cites a missing
fact or uses trade wording. A fixed template is shown instead.

**Conductor:** keyword rules first. If none match, a model may only choose a question type from a fixed list. Stock
names and horizons are always read by code.

Code: `narrator.py`, `numbers.py`, `facts.py`, `conductor.py`
</details>

<details>
<summary><b>Auditor</b> and <b>Sentinel</b></summary>

**Auditor:** resolves forecasts, measures calibration, detects drift (3 windows of 60 sessions in a row outside
tolerance), fits likelihood ratios, trust and tau, and runs the research evaluation.

**Sentinel:** fires when a probability crosses your level or an agent changes its view, once per change.

Code: `backend/services/auditor/`, `backend/services/sentinel/`
</details>

---

<a id="maths"></a>
## <img src="docs/images/icons/maths.svg" width="22" height="22" alt="">&nbsp; The maths, step by step

```mermaid
flowchart TB
    A["① Volatility and range"] --> B["② Base rates"] --> C["③ Likelihood ratios"]
    C --> D["④ Weight each item"] --> E["⑤ Temper with tau"] --> F["⑥ Probabilities"] --> G{"⑦ Edge?"}

    classDef math fill:#bfdbfe,stroke:#1d4ed8,color:#111
    classDef verdict fill:#fde68a,stroke:#b45309,color:#111
    class A,B,C,D,E,F math
    class G verdict
```

### ① Volatility and range

Daily variance uses an exponentially weighted average, so recent days count more:

```
variance(today) = 0.94 × variance(yesterday) + 0.06 × return(today)²
sigma_h         = √(h × variance)          h = 1, 5 or 20 sessions
```

The three outcomes are cut at one `sigma_h`:

| Outcome | Return over the horizon |
|---|---|
| Re-rating | above `+sigma_h` |
| Range-bound | between `−sigma_h` and `+sigma_h` |
| De-rating | below `−sigma_h` |

### ② Base rates

Count how often each outcome happened across all labelled past sessions.

### ③ Likelihood ratios

```
LR(signal, outcome) = P(outcome | signal fired) / P(outcome)
```

Rare signals are pulled towards 1 with 20 imaginary average cases; under 30 observations a signal is ignored (LR = 1).

### ④ Weight each item

```
weight = trust × cluster discount × age decay × Skeptic factor
cluster discount = 1 / √(items with the same cause that day)
age decay        = 0.5 ^ (age / half-life)
trust            = 1 + 10 × (n / (n + 50)) × average gain,   kept between 0 and 1.5
```

"Gain" is how much better the log score was with that agent's evidence than without it.

### ⑤ Temper with tau

`tau` is chosen from 0.00 to 2.00 (steps of 0.05) as whatever scored best on at least 500 resolved beliefs.
**tau = 0 means the evidence has shown no value**, and the belief stays at the base rate.

### ⑥ Probabilities

```
log score(outcome) = log base rate(outcome) + tau × Σ weight(i) × log LR(i, outcome)
probability        = softmax(log score)
```

### ⑦ Is it an edge?

A belief is marked **no edge** if any of these hold: stale data, tau of zero, failing calibration, total weight under
0.5, an 80% range wider than the limit (6%, 12%, 25% for 1, 5, 20 sessions), a recent large unexplained price jump,
a move under 2 points from the base rate, or a move of a size that has not beaten the base rate in at least 100 past
cases.

### Worked example (numbers invented for study)

| | Re-rating | Range | De-rating |
|---|---:|---:|---:|
| Base rate | 14.0% | 72.0% | 14.0% |
| LR of a strong breakout | 1.20 | 0.97 | 0.95 |
| **Result** | **15.1%** | **71.2%** | **13.7%** |

The breakout is 3 sessions old with a half-life of 3, so its weight is 0.5 (trust 1, alone in its cluster); tau is
0.8. The largest move is 1.1 points, which is under 2, so the verdict is **no edge**.

---

<a id="data"></a>
## <img src="docs/images/icons/data.svg" width="22" height="22" alt="">&nbsp; Data model and events

### Database areas

| Schema | Holds | Main tables |
|---|---|---|
| `market` | Prices and company data | `bars_1d`, `bars_1m`, `instruments`, `financial_results`, `deals`, `institutional_flows` |
| `docs` | Collected documents | `documents`, `extractions`, `document_events`, `feed_health` |
| `ledger` | The append-only record | `forecasts`, `evidence`, `belief_versions`, `challenges`, `lr_tables`, `reliability`, `tempering`, `agent_reports`, `analysis_reports`, `alerts`, `pipeline_runs`, `conversations` |
| `projection` | Current state for fast reads | `belief_state_current`, `evidence_active` |
| `app`, `platform`, `tenant` | Settings, universe, watchlists, rules, accounts, audit | `universes`, `watchlists`, `alert_rules` |

ℹA `trading` schema remains from an earlier design; nothing in the platform places orders.

### Main events

| Topic | Meaning |
|---|---|
| `market.ticks` → `market.bars.*` → `market.signals` | Live prices becoming bars and signals |
| `forecast.issued`, `forecast.resolved` | A forecast made, and later judged |
| `evidence.created`, `challenge.raised` | New finding, new objection |
| `reliability.updated`, `belief.updated` | Trust changed, belief changed |
| `drift.detected` | Calibration has been off for a while |

---

<a id="results"></a>
## <img src="docs/images/icons/results.svg" width="22" height="22" alt="">&nbsp; Results

**Question:** does a team of agents with learned trust and a Skeptic beat one agent or a simple volatility model?

**Answer so far:** **no.** Brier score, June to December 2026, 50 stocks, lower is better:

| Forecaster | 1 session | 5 sessions | 20 sessions |
|---|---:|---:|---:|
| Volatility model | 0.4349 | **0.4557** | **0.5514** |
| Base rate only | 0.4331 | 0.4594 | 0.5792 |
| Technical alone | **0.4325** | 0.4603 | 0.5799 |
| Quant alone | 0.4332 | 0.4602 | 0.5756 |
| Platform | 0.4327 | 0.4601 | 0.5806 |
| Platform without Skeptic | 0.4328 | 0.4599 | 0.5813 |
| Verdict against the volatility model | not significant | not significant | significantly worse |

| Lesson |
|---|
| Price signals moved probabilities very little because they showed little value |
| Learned trust stayed close to equal trust |
| Only two agents could be tested; news, results and deals are unproven |
| The strength demonstrated is **traceability and honest measurement** |

Method and limits: [`docs/RESULTS.md`](docs/RESULTS.md).

---

<a id="quality"></a>
## <img src="docs/images/icons/quality.svg" width="22" height="22" alt="">&nbsp; Safety, testing and quality

| Area | How |
|---|---|
| Sign-in | Password login issuing short-lived tokens |
| Network | Services and containers listen on localhost |
| Secrets | Kept in `.env`, never committed; a pre-commit secret scan is configured |
| Tests | Over 1,100 backend tests with pytest, frontend tests with Vitest |
| Style and types | Ruff, mypy strict, TypeScript |
| CI | GitHub Actions for backend, frontend, isolation, evaluations and migrations |
| Reproducibility | Same inputs give the same beliefs; model replies can be recorded and replayed |
| Observability | Health checks and metrics on services; Prometheus and Grafana available |

---

<a id="run"></a>
## <img src="docs/images/icons/run.svg" width="22" height="22" alt="">&nbsp; Run it

### Start here: you just cloned this repository

The repository is private, so ask the owner to add your GitHub account first. Then:

```bash
git clone https://github.com/prajwal-priyadarshan/StockSense.git
cd StockSense
```

Pick one way to go on:

| I want to | Needs | Go to |
|---|---|---|
| **Look around the web app in two minutes** | Node.js only. No backend, no keys | [Quick look with sample data](#quick-look) |
| **Run the whole platform on my computer** | Everything in the table below | [First start](#first-start) |

<a id="quick-look"></a>
#### Quick look with sample data

This shows the web app with made-up figures for twelve Nifty 50 names and nothing else running. Nothing is sent
anywhere, and the notice at the bottom of each page says the data is for illustration only.

```bash
make fe-install
VITE_DEMO_DATA=true npm --prefix frontend run dev
```

Open <http://localhost:5173>. On Windows PowerShell, set the variable first with `$env:VITE_DEMO_DATA="true"`, then run
`npm --prefix frontend run dev`. Without that variable the same command shows data from your own backend.

### You need

| Tool | Used for |
|---|---|
| Python 3.11+ and [uv](https://docs.astral.sh/uv/) | Backend |
| Node.js | Web app |
| Docker with Compose | Database, events, workflow server |
| Broker API credentials | Market data |
| OpenAI-compatible model (optional) | Written answers |

### First start

Do the clone step above first. Then, from the repository folder:

**1.** Copy the settings file, then fill in broker credentials, `GATEWAY_LOGIN_PASSWORD` and, optionally,
`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`:

```bash
cp .env.example .env
```

**2.** Install the backend:

```bash
make setup
```

**3.** Start containers, database and services:

```bash
make run
```

**4.** Publish the list of 50 stocks:

```bash
backend/scripts/seed_universe
```

**5.** Load a year of price history, from the `backend/` folder:

```bash
uv run python -m stocksense_price_scout.main
```

**6.** Replay past days so there are outcomes to learn from:

```bash
backend/scripts/run_eod --backfill-from <date> --backfill-to <date>
```

**7.** Register the daily 16:00 IST run:

```bash
backend/scripts/temporal_schedule
```

**8.** Install the web app:

```bash
make fe-install
```

**9.** Start it and open <http://localhost:5173>:

```bash
make fe-dev
```

### Sample data on the public website

The Vercel build has no backend, so it runs in an **illustration mode** with twelve Nifty 50 names (HDFCBANK, TCS, RELIANCE and others) used as labels only. Every price, agent view, alert, chat answer and track record is invented. A notice at the bottom of
every page says the data is for illustration only, and nothing is sent to a gateway. It is switched on by `VITE_DEMO_DATA=true` in
[`vercel.json`](vercel.json). **A local run never uses it unless you ask for it with `VITE_DEMO_DATA=true` ([quick look](#quick-look)), and by default always shows your own data.**

### Visitor statistics

The Vercel build also loads [Vercel Web Analytics](https://vercel.com/docs/analytics): visitors, page views, pages,
referrers, countries, devices and browsers, counted without cookies and without naming anyone. It needs
**Analytics > Enable** to be clicked once in the Vercel project, followed by a new deployment. The free Hobby plan
includes 50,000 events a month. A local run loads nothing.

### Everyday commands

| Command | Does |
|---|---|
| `make run` | Start everything |
| `make status` | Service health |
| `make stop` | Stop services |
| `make down` | Stop containers |
| `make check` | Lint, types, tests |
| `backend/scripts/run_eod` | Run the daily cycle over stored prices |
| `backend/scripts/run_evaluation` | Reproduce the research results |
| `backend/scripts/import_market_data` | Import results and deal files |
| `backend/scripts/demo_snapshot` | Prepare an offline demo ([`docs/DEMO.md`](docs/DEMO.md)) |

### Give the sleeping agents data

| Agent | What to do |
|---|---|
| News | Read a publisher's terms, then set `NEWS_FEEDS` in `.env` |
| Fundamental | Import quarterly results files |
| Flow | Import bulk, block and institutional files |

Formats: [`docs/DATA-SOURCES.md`](docs/DATA-SOURCES.md).

### If something looks wrong

| Symptom | Fix |
|---|---|
| Pages empty or errors | Containers are stopped: `make run` |
| Data shows days behind | Check services and broker credentials; the next run catches up |
| Answers are plain lists | No model endpoint set or reachable |
| Agent says "No view" | It has no data yet |

More in [`docs/runbooks/`](docs/runbooks/).

### Repository layout

```
StockSense-AI/
├── backend/
│   ├── packages/      shared libraries: agents, belief, quant, data access, security
│   ├── services/      gateway, belief engine, auditor, sentinel, live path, scouts
│   ├── workflows/     daily run and deep analysis
│   ├── migrations/    database schema
│   ├── scripts/       operator commands
│   └── replay/        replay, fitted models, reports
├── frontend/       web app
├── infra/          Docker Compose and monitoring
└── docs/           architecture, agents, results, plan, API, decisions
```

---

<a id="recap"></a>
## <img src="docs/images/icons/recap.svg" width="22" height="22" alt="">&nbsp; Quick recap

### In sixty seconds

1. Daily prices (and, when enabled, filings, results and deals) come in.
2. Six analyst agents each report evidence with sources.
3. Code weighs the price evidence against base rates, with learned trust.
4. The Skeptic lowers weak evidence and can block, never boost.
5. If the result barely differs from usual odds, it says no edge.
6. Later the Auditor scores it and refits.
7. So far the platform has not beaten a volatility model, and says so.

### Questions worth being able to answer

<details><summary>Why is it called multi-agent?</summary>

Separate components with their own job and a shared contract: six analysts, plus a Conductor, Skeptic, Narrator,
Auditor and Sentinel. Each can fail without stopping the rest.
</details>

<details><summary>Why can't the language model predict the stock?</summary>

Its numbers cannot be traced or tested reliably, and it may have seen what happened after old documents. It only reads
and writes, and both are checked.
</details>

<details><summary>Why are most stocks marked "no edge"?</summary>

On past data these signals rarely moved the odds in a way that paid off. Saying so is more useful than inventing
confidence.
</details>

<details><summary>How is cheating on past data prevented?</summary>

Every fit uses only outcomes known by that day, evidence dated later blocks the belief, and newer rules apply from a
fixed date.
</details>

<details><summary>What happens if one agent or source fails?</summary>

It is shown as missing, the report is labelled partial, and everything else carries on.
</details>

<details><summary>Why use Temporal instead of a simple scheduled script?</summary>

Each step is recorded and retried, a crash resumes where it stopped, and deep analysis progress can be streamed.
</details>

<details><summary>What would you build next?</summary>

Collect real news, results and deals; test whether those agents add value; and try starting beliefs from the
volatility model's probabilities, which beat the base rate at 20 sessions.
</details>

---

<a id="limits"></a>
## <img src="docs/images/icons/limits.svg" width="22" height="22" alt="">&nbsp; Limits and open work

| Limit |
|---|
| One user, run locally; no trading, no advice |
| Today's Nifty 50 members are applied to past data |
| News, fundamental and flow agents have no data until provided; their value is unmeasured |
| A stock with an unadjusted split or bonus shows a far too wide range until prices are corrected |
| Model-written text passes number checks but can still word a meaning poorly; rely on the figures and cards |
| The daily run has not yet been observed unattended for 20 sessions |
| Broker data terms and publisher terms are yours to check |

## <img src="docs/images/icons/more.svg" width="22" height="22" alt="">&nbsp; Read more

| Document |
|---|
| [Design](docs/ARCHITECTURE.md) |
| [Agents](docs/AGENTS.md) |
| [Results](docs/RESULTS.md) |
| [HTTP API](docs/API.md) |
| [Decisions](docs/adr/) |
| [Build plan](docs/MULTI-AGENT-PLATFORM-PLAN.md) |
| [Contributing](CONTRIBUTING.md) |
