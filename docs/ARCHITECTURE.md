# StockSense architecture

How the platform works today. The design this replaced, including trading and multi-tenant plans, is kept in
[`archive/ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md); section numbers cited in code comments refer to that file.

## 1. The idea in four lines

1. **Analyst agents** look at one stock as of one day and return **evidence**, each item with its source. Never a probability.
2. **Code** turns evidence into probabilities, using ratios fitted on past outcomes.
3. A **Skeptic** challenges the evidence; an **Auditor** scores every forecast once its outcome is known and adjusts trust.
4. A language model only **reads documents** and **phrases facts**; its numbers are checked and its answer has a fallback.

## 2. The daily flow

```mermaid
flowchart LR
    broker["Broker data"] --> bars[("Daily bars")]
    files["Filings, results,<br/>deal files"] --> docs[("Documents")]
    bars --> agents["Analyst agents"]
    docs --> agents
    agents --> reports[("Agent reports")]
    bars --> belief["Belief engine"]
    belief --> skeptic["Skeptic"]
    skeptic --> belief
    belief --> ledger[("Beliefs and forecasts")]
    ledger --> auditor["Auditor: score, refit trust"]
    auditor --> belief
    ledger --> screens["Dashboard, stock page,<br/>chat, alerts"]
    reports --> screens
```

The end-of-day workflow (Temporal, 16:00 IST on weekdays) runs: refresh bars, collect news, issue forecasts,
analyse every stock, form beliefs, resolve matured forecasts, report calibration, run alerts. Each step is recorded in
`ledger.pipeline_runs`, a missed day is caught up, and a step that fails does not silently disappear.

## 3. The belief rule

For each stock and horizon (1, 5 and 20 sessions) the outcome is one of three scenarios: **re-rating**,
**range-bound**, **de-rating**, defined by the volatility forecast made on the issue day
([ADR 0007](adr/0007-horizons-and-scenarios.md)).

```
log score(s) = log base rate(s) + tau * sum over evidence i of  w_i * log LR(key_i, s)
probabilities = softmax(log score)
w_i = trust(agent) * cluster discount * age decay * Skeptic factor
```

- `LR` is how much more often a signal preceded a scenario than average, fitted only on outcomes already known.
- `trust` is fitted from resolved beliefs: did including this agent improve the log score?
- `tau` can fit to zero, meaning the evidence has shown no value and the belief is the base rate. The screen says so.
- A move away from the base rate counts as an **edge** only if past moves of that size beat the base rate.

Only the technical and quant agents move beliefs. The others are shown as context until enough history exists to fit
ratios for them.

## 4. The Skeptic

| Check | What it does |
|---|---|
| Stale data, or evidence dated after the belief | Blocks the belief |
| Few past cases behind a signal | Lowers its weight |
| One story carrying most of the weight | Lowers its weight |
| A signal that has not worked in today's market regime | Halves its weight |
| Signals pointing opposite ways, or one signal deciding the lean | Reads the range wider |
| On-demand report: a claim from one source, agents disagreeing | Notes it for the reader |
| On-demand report: a model reads the text | Advisory notes only; changes no number |

The Skeptic never raises confidence.

## 5. Asking questions

- **Analyse a stock** (button or "analyse TCS" in chat): a Temporal workflow fixes the data date, runs each agent as its
  own step, runs the Skeptic, reads the belief, writes the report and has a model review it. A failed agent is shown as
  missing; the rest finish.
- **Chat**: a rule-based Conductor picks the kind of question and the stock. When no word matches, a model may choose
  the kind from a fixed list. Requests to buy or sell get the belief and a plain statement that this is not advice.
- **Narrator**: receives numbered facts, may only phrase them, and is rejected if it adds a number, a missing citation,
  trade wording or an unnamed source. One agent's view is shown exactly as stored.

## 6. Parts

| Part | Where (under `backend/`) |
|---|---|
| Agent contract and analysts | `packages/agents` |
| Belief rule, ratios, trust, Skeptic factors | `packages/belief`, `packages/agents/skeptic.py` |
| Volatility, forecasts, regime, scoring | `packages/quant` |
| Daily jobs and the evaluation | `services/auditor` |
| Document, result and deal collection | `services/scouts` |
| API, chat | `services/gateway` |
| Live prices and intraday belief | `services/tick_ingest`, `stream_engine`, `belief_engine`, `technical_analyst`, `push` |
| Rankings and alerts | `services/ranking`, `services/sentinel` |
| Workflows | `workflows` |
| Web app | `../frontend` |

Storage: PostgreSQL with TimescaleDB (the ledger is append-only), Redis (hot copies), Redpanda (events), SeaweedFS
(files). All run locally in Docker.

## 7. Rules the code holds to

- **Point in time.** A day's belief uses only what was known by that day's close, so replaying a day reproduces it.
  Rules added later apply from a fixed date.
- **Sources.** Every evidence item names a bar, a quoted passage, a result row or a deal.
- **Missing is stated.** "No view" and "no edge" always say why.
- **No orders.** There is no trading path ([ADR 0023](adr/0023-multi-agent-platform-scope.md)).

Further reading: [`AGENTS.md`](AGENTS.md), [`RESULTS.md`](RESULTS.md), [`API.md`](API.md),
[`DATA-SOURCES.md`](DATA-SOURCES.md), [`adr/`](adr/).
