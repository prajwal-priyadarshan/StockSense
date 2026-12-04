# StockSense

A multi-agent analysis platform for Indian (NSE) stocks. Specialist agents read one stock, a Skeptic challenges them,
code turns their evidence into probabilities, and an Auditor later scores every one. It says what it thinks, how sure
it is, why, and how reliable it has been before.

**It places no orders and gives no investment advice.** A capstone and research project, run locally.

## What you see

- **Dashboard:** the Nifty 50 with each agent's view and the stocks where agents disagree.
- **Stock page:** price with expected ranges for 1, 5 and 20 sessions, scenario probabilities, each agent's findings and
  the evidence behind them.
- **Deep analysis:** agents run live, then a cited report and the Skeptic's challenges.
- **Chat:** "analyse TCS", "what does the technical agent say about INFY", "compare TCS and INFY".
- **Track record:** stated chances against what happened, and the trust each agent has earned.
- **Alerts:** on a probability crossing a level, or an agent changing its view.

## How it works

```mermaid
flowchart LR
    data["Prices, filings,<br/>results, deals"] --> agents["Analyst agents<br/>(evidence with sources)"]
    agents --> belief["Belief engine<br/>(code makes the numbers)"]
    skeptic["Skeptic"] --> belief
    belief --> you["Screens, chat, alerts"]
    belief --> auditor["Auditor<br/>(scores outcomes, sets trust)"]
    auditor --> belief
```

| Agent | Looks at | Moves probabilities | Has data today |
|---|---|:-:|:-:|
| Technical | Trend, breakouts, gaps, volume | yes | yes |
| Quant | Volatility and price range | yes | yes |
| Regime | Calm or volatile market | no | yes |
| News & Filings | Announcements, quoted word for word | no | needs a feed |
| Fundamental | Quarterly results | no | needs imported files |
| Flow | Bulk and block deals | no | needs imported files |

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/AGENTS.md`](docs/AGENTS.md).

## Does it predict better?

**Not so far.** Over June to December 2026 the platform did not beat a simple volatility baseline at 1 or 5 sessions,
and was significantly worse at 20. Only the two price-based agents could be tested. See
[`docs/RESULTS.md`](docs/RESULTS.md).

## Run it

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Node, and Docker with Compose.

```bash
cp .env.example .env
```

Fill in the broker credentials (for market data), a login password (`GATEWAY_LOGIN_PASSWORD`) and, optionally, any
OpenAI-compatible model endpoint (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`; free tiers and local models work).
Without a model, answers are plain lists of facts. Never commit `.env`.

```bash
make setup
```

```bash
make run
```

```bash
make fe-install
```

```bash
make fe-dev
```

A new installation also needs the universe published (`backend/scripts/seed_universe`), price history loaded and a
first end-of-day run (`backend/scripts/run_eod`). `backend/scripts/temporal_schedule` registers the daily run.

| Command | Does |
|---|---|
| `make status` / `make stop` | Service health / stop services |
| `make check` | Lint, types, backend and frontend tests |
| `backend/scripts/run_evaluation` | The evaluation in `docs/RESULTS.md` |
| `backend/scripts/import_market_data` | Import results and deal files |

For a demo without a network, see [`docs/DEMO.md`](docs/DEMO.md).

## Repository

| Path | Contents |
|---|---|
| `backend/packages/` | Agents, belief, quant and shared libraries |
| `backend/services/`, `backend/workflows/` | Running services and Temporal workflows |
| `backend/migrations/`, `backend/scripts/` | Database and operator commands |
| `backend/replay/` | Replay, fitted models and reports |
| `frontend/` | Web app (React, Vite, TypeScript) |
| `infra/` | Docker Compose and monitoring |
| `docs/` | Architecture, agents, results, plan, API, decisions |

## Limits

One user, local only. Today's index members are applied to past data. Broker data terms and each publisher's terms are
yours to check before collecting. The plan and what is still open:
[`docs/MULTI-AGENT-PLATFORM-PLAN.md`](docs/MULTI-AGENT-PLATFORM-PLAN.md). Engineering rules:
[`CONTRIBUTING.md`](CONTRIBUTING.md).
