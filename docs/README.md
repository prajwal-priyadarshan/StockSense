# StockSense — Project Guide

> A real-time, multi-agent finance bot for Indian equities that analyses the market as it moves,
> models uncertainty explicitly, reasons from traceable evidence, and learns from scoring its own
> past forecasts.

This folder is the canonical guide for building StockSense. It is written to be followed phase by
phase. Every phase has its own README with goals, step-by-step instructions, the files it adds,
acceptance criteria, and what it hands off to the next phase.

---

## 1. What StockSense is (one paragraph)

When you open the StockSense web app you see live stocks: prices, a live screener, and for each
stock a **belief state** — probabilities for a small set of scenarios (e.g. re-rating, range-bound,
de-rating), a forecast range for each horizon, the current market regime, and the evidence behind
all of it. You can chat with it ("how risky is TCS right now?", "what changed in my holdings
today?"), receive alerts when a belief shifts materially, and approve paper or live trades that it
proposes. Every number is computed by deterministic code; LLM agents only extract evidence and
explain. A dedicated **Skeptic** attacks every conclusion, and an **Auditor** scores every past
forecast so the system learns how much to trust each source of evidence.

## 2. How to use this guide

1. Read `PRD.md` first — it defines *what* is being built and why, and what "done" means for users.
2. Read `ARCHITECTURE.md` — the system design, components, data flows and principles.
3. Read `TRD.md` — the technical contract: service specs, schemas, APIs, algorithms, NFRs.
4. Build phase by phase using `phases/PHASE-XX-*.md`. Do **not** skip phases; each phase's
   outcomes are the next phase's prerequisites.
5. Record every significant decision as an ADR in `docs/adr/` (template in TRD §17).
6. Anything tagged **[VERIFY]** is a fact the author was not certain about (library behaviour,
   broker limits, regulations, licences, pricing). Verify it against the primary source before
   relying on it, and record the answer in the Verification Register (TRD §18).

## 3. Document map

| File | Purpose |
|---|---|
| `README.md` | This index, conventions, phase overview, glossary |
| `PRD.md` | Product requirements: vision, users, features, acceptance criteria, metrics |
| `ARCHITECTURE.md` | System architecture: principles, components, flows, data, scaling, safety |
| `TRD.md` | Technical requirements: stack, service specs, schemas, APIs, algorithms, NFRs, testing |
| `phases/PHASE-00-research-and-bootstrap.md` | Verify external constraints, make ADRs, bootstrap repo |
| `phases/PHASE-01-foundation.md` | Infra, event schemas, clock, replay harness |
| `phases/PHASE-02-realtime-data.md` | Tick ingestion, stream engine, live prices to the browser |
| `phases/PHASE-03-uncertainty-core.md` | Quant models, forecasts, Auditor, calibration on replay |
| `phases/PHASE-04-belief-layer.md` | Evidence ledger, Belief engine, live screener |
| `phases/PHASE-05-agents-and-chat.md` | LLM gateway, Conductor, Analysts, Skeptic, Narrator, chat |
| `phases/PHASE-06-alerts-and-deep-analysis.md` | Sentinel, notifications, durable deep-analysis workflows |
| `phases/PHASE-07-risk-oms-paper-trading.md` | Risk Warden, OMS, SimBroker, approvals, paper trading |
| `phases/PHASE-08-live-trading.md` | Kite broker adapter, reconciliation, compliance, go-live |

## 4. Phase overview

| Phase | Goal | Key outcome you can demo | Depends on |
|---|---|---|---|
| 00 | Research, decisions, repo bootstrap | Verified constraints + ADRs + empty monorepo that builds | — |
| 01 | Foundation | `docker compose up` brings up all infra; events round-trip; replay harness runs | 00 |
| 02 | Real-time data | Live NSE prices streaming into a test page; bars in TimescaleDB | 01 |
| 03 | Uncertainty core | Calibrated forecast ranges per stock; calibration report from replay | 02 |
| 04 | Belief layer | Live belief states + live screener updating in the browser | 03 |
| 05 | Agents and chat | Ask questions in chat; answers cite evidence; Skeptic challenges shown | 04 |
| 06 | Alerts and deep analysis | Belief-shift alerts in-app; on-demand deep analysis streams in | 05 |
| 07 | Risk, OMS, paper trading | Proposed trades → risk checks → approve in-app → simulated fills | 06 |
| 08 | Live trading | Approved orders placed via Kite with reconciliation and kill switch | 07 |

## 5. Global conventions

### 5.1 Definition of Done (applies to every phase)
- All acceptance criteria in the phase README are met and demonstrated.
- Automated tests for the phase pass in CI (unit, integration, and — from Phase 01 — replay tests).
- New services expose health, readiness and Prometheus metrics endpoints.
- New events have versioned schemas in `packages/schemas` and are listed in the event catalogue.
- Docs updated: the phase README's "Outcome log" section filled in; any new ADRs committed.
- No secret is committed; `.env.example` updated for any new configuration.

### 5.2 Engineering rules
- **Code computes, LLMs interpret.** No LLM output is ever used as a number in a calculation.
- **Never read the system clock directly.** Always use the injected `Clock` (see ARCHITECTURE §3.4).
- **Every event consumer is idempotent.** Processing the same event twice must be harmless.
- **Every stored fact is bitemporal.** It records `valid_time` and `known_time`.
- **Every workflow run pins a data snapshot.** Agents in one run never see different data.
- **Small, reviewed changes.** One logical change per commit/PR.

### 5.3 Tags used in these docs
- **[VERIFY]** — uncertain external fact; verify before depending on it.
- **[DECISION]** — requires an ADR before implementation.
- **[TARGET]** — a design goal, not a measured result.

## 6. Glossary

| Term | Meaning |
|---|---|
| Evidence item | A structured, sourced claim about a stock with direction, horizon, strength, half-life and a falsification condition |
| Belief state | Per stock and horizon: scenario probabilities, return distribution quantiles, regime probabilities, confidence, no-edge flag |
| Scenario | One of a small fixed set of outcomes per horizon (e.g. `rerate`, `range`, `derate`) |
| No edge | Explicit abstention: evidence conflicts or uncertainty is too wide to give a view |
| Reliability weight | Learned trust in a source/analyst per regime, based on its scored track record |
| Calibration | Whether stated probabilities/intervals match observed frequencies |
| Coverage | Fraction of outcomes that fell inside a stated interval (e.g. 80% interval should cover ~80%) |
| Brier score | Mean squared error of probabilistic forecasts for discrete outcomes (lower is better) |
| CRPS | Continuous Ranked Probability Score for distribution forecasts (lower is better) |
| Snapshot | Content-hashed, immutable set of data a workflow run is pinned to |
| Replay | Re-running recorded events through live services with a simulated clock (= backtest) |
| Three speeds | Instant (code, sub-second), Fast (event-triggered LLM, seconds), Deep (on-demand multi-agent) |
| Skeptic | Agent that attacks conclusions; can lower confidence or block trades, never raise confidence |
| Auditor | Service that scores resolved forecasts and updates reliability weights |
| OMS | Order Management System (order state machine, broker adapters, reconciliation) |

## 7. Disclaimer

StockSense is a personal research and learning project. Its outputs are not investment advice.
Live trading (Phase 08) must only proceed after verifying current SEBI rules for retail
algorithmic trading and your broker's API requirements **[VERIFY]**.
