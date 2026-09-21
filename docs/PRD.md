# StockSense — Product Requirements Document (PRD)

| Field | Value |
|---|---|
| Product | StockSense |
| Document | PRD |
| Status | Draft v1 |
| Owner | Prajwal |
| Related | `ARCHITECTURE.md`, `TRD.md`, `phases/*` |

---

## 1. Vision

StockSense is a real-time finance bot for Indian equities that tells you not just *what* it thinks
about a stock, but *how sure it is*, *why*, and *how reliable it has been before*. It combines live
market data, filings, news and flows through a team of specialised agents, converts everything into
traceable evidence, maintains a calibrated belief about each stock, and is honest enough to say
"no edge" when the evidence doesn't support a view.

## 2. Problem statement

Existing tools and open-source AI finance agents typically:

1. Produce a single prediction or a confident verdict without a calibrated measure of uncertainty.
2. Let LLMs generate numbers, making outputs non-reproducible and sometimes fabricated.
3. Never check whether their past confidence matched reality, so they never learn to be less
   (or more) confident.
4. Are built around US data sources and don't fit NSE/BSE realities (F&O ban lists, circuit
   limits, promoter pledges, bulk/block deals, FII/DII flows).
5. Update end-of-day or on request, not continuously while the market moves.

## 3. Goals

| ID | Goal |
|---|---|
| G1 | Live analysis: while the market is open, the app reflects price moves and new evidence within seconds |
| G2 | Calibrated uncertainty: stated probabilities and intervals match observed frequencies over time |
| G3 | Traceability: every number and claim links to the evidence and raw data behind it |
| G4 | Honesty: explicit "no edge" when evidence conflicts or uncertainty is too wide |
| G5 | Conversational access: ask questions in natural language and get evidence-cited answers |
| G6 | Discovery: a live screener that surfaces stocks worth attention |
| G7 | Safe action: alerts and trade proposals with layered safety and human approval |
| G8 | Self-improvement: the system measurably learns which evidence to trust in which regime |

## 4. Non-goals (v1)

- Beating the market or guaranteeing returns. Success is calibration and usefulness, not alpha.
- High-frequency or latency-sensitive trading strategies.
- Multi-user SaaS, billing or public sign-up. v1 is a single-user personal system.
- Options strategy construction and derivatives execution (F&O *data* is used as evidence only).
- Mobile apps (the API is designed so they can be added later).
- Polished frontend design (backend-first; the UI is a functional client until later).

## 5. Users

### 5.1 Primary user — "The builder-investor" (v1)
A technically strong individual investor in Indian equities who:
- Holds positions via Zerodha/Kite and follows a watchlist.
- Understands probability and wants uncertainty, not verdicts.
- Wants to research quickly during market hours and be alerted to meaningful changes.
- Will only allow automated trading with explicit approval and hard risk limits.

### 5.2 Future users (out of scope for v1)
Other retail investors; would require multi-tenancy, onboarding, compliance review and support.

## 6. Core product concepts

| Concept | User-facing meaning |
|---|---|
| Belief state | "Here is what I think, with probabilities, for the next N days" |
| Scenario | A named outcome, e.g. Re-rating / Range-bound / De-rating |
| Forecast range | e.g. "80% range: −6% to +8% over 20 trading days" |
| Regime | e.g. Calm / Trending / Stressed, with probability |
| Evidence | The facts and signals behind a belief, each with source and freshness |
| Challenge | A Skeptic objection, e.g. "news is single-source", "data is stale" |
| No edge | "I don't have a reliable view right now" |
| Track record | How well-calibrated StockSense has been for this kind of call |

## 7. Features and requirements

Priority: **P0** = required for v1 core, **P1** = required for v1 complete, **P2** = later.

### F1 — Live dashboard and screener (P0)
**User stories**
- As a user, when I open the app during market hours, I see my watchlist with live prices and
  each stock's current belief summary.
- As a user, I see live screener lists: largest belief shifts, unusual activity for the regime,
  evidence-vs-trend conflicts, strongest calibrated setups.
- As a user, outside market hours, I see the last close, overnight evidence and pre-open context.

**Acceptance criteria**
- AC1.1 Initial dashboard loads from a single snapshot request.
- AC1.2 Price updates reach the screen within the "Instant" target (ARCHITECTURE §3.1) **[TARGET]**.
- AC1.3 Screener lists update without page refresh and show "as of" timestamps.
- AC1.4 Market status (pre-open/open/closed/holiday) is always visible.
- AC1.5 A stock flagged "no edge" is shown as such, never hidden or recoloured as neutral.

### F2 — Stock page (P0)
**User stories**
- As a user, I open a stock and see its belief state per horizon, forecast ranges, regime,
  evidence list, active challenges and track record.
- As a user, I can click any piece of evidence to see its source, time and what would falsify it.

**Acceptance criteria**
- AC2.1 Cached numbers render immediately; deep analysis streams in progressively.
- AC2.2 Every displayed number has a provenance link (evidence IDs → raw data).
- AC2.3 Scenario probabilities always sum to 100% (± rounding).
- AC2.4 Each LLM-written summary shows its age and the snapshot it was based on.

### F3 — Chat analyst (P0)
**User stories**
- As a user, I ask natural-language questions about stocks, sectors, my holdings or the market.
- As a user, follow-up questions keep context ("and its peers?").
- As a user, if my question is ambiguous, the bot asks a clarifying question.

**Acceptance criteria**
- AC3.1 Answers stream token by token.
- AC3.2 Every numeric claim in an answer comes from a tool call to deterministic services; the
  answer cites evidence IDs.
- AC3.3 If data needed is unavailable or stale, the answer says so explicitly.
- AC3.4 The bot never states a probability it did not receive from the Belief engine.
- AC3.5 Answers include a "not investment advice" footer where recommendations are implied.

### F4 — Alerts (P1)
**User stories**
- As a user, I define alert rules (e.g. "de-rating probability on any holding rises above 40%",
  "regime flips to Stressed for Nifty", "high-severity filing on watchlist stock").
- As a user, I receive alerts in an in-app notification centre in real time.

**Acceptance criteria**
- AC4.1 Alerts fire on belief/regime/evidence changes, not only price thresholds.
- AC4.2 Each alert links to the belief change and evidence that caused it.
- AC4.3 Alerts are de-duplicated and rate-limited per rule.
- AC4.4 Alerts persist and can be marked read.

### F5 — Deep analysis (P1)
**User stories**
- As a user, I trigger a deep analysis of a stock and watch it build: data → analysts → skeptic →
  belief update → narrative.

**Acceptance criteria**
- AC5.1 Runs as a durable workflow; a service restart does not lose progress.
- AC5.2 Progress events stream to the UI stage by stage.
- AC5.3 Results are cached with snapshot ID and age.
- AC5.4 LLM cost per run is tracked and capped by budget.

### F6 — Trade proposals and approvals (P1 paper / P2 live)
**User stories**
- As a user, StockSense proposes trades when beliefs cross my configured thresholds.
- As a user, I approve or reject each proposal in-app; nothing executes without approval.
- As a user, I can hit a kill switch that halts all trading instantly.

**Acceptance criteria**
- AC6.1 Every proposal shows: rationale, belief state, risk check results, Skeptic challenges,
  size, limits and expected range of outcomes.
- AC6.2 Risk limits are enforced in code and cannot be overridden by any agent.
- AC6.3 Paper trading uses the same code path as live, differing only in the broker adapter.
- AC6.4 Live orders are reconciled against the broker; mismatches raise an alert and pause trading.
- AC6.5 Full audit trail for every order state transition.

### F7 — Calibration transparency (P0)
**User stories**
- As a user, I see how well-calibrated StockSense has been overall, per horizon, per regime, and
  per evidence source.

**Acceptance criteria**
- AC7.1 Reliability diagrams, interval coverage and Brier/CRPS over rolling windows.
- AC7.2 Each stock page shows the relevant track record.
- AC7.3 Metrics are computed only from forecasts issued before outcomes were known.

### F8 — Portfolio awareness (P1)
**User stories**
- As a user, StockSense knows my holdings (via Kite) and answers with them in mind
  ("your exposure to IT rose after today's move").

**Acceptance criteria**
- AC8.1 Holdings are synced read-only on a schedule and on demand.
- AC8.2 Portfolio data is stored encrypted and never sent to an LLM beyond what the question needs.

### F9 — Replay and backtest (P0, internal)
**User stories**
- As the builder, I can replay any recorded period through the full system and get identical
  results, and evaluate model changes before promoting them.

**Acceptance criteria**
- AC9.1 Replaying the same period twice produces byte-identical belief outputs (deterministic mode).
- AC9.2 Replays run faster than real time.
- AC9.3 Promotion of a new model requires a replay report showing calibration no worse than current.

## 8. UX principles

1. **Uncertainty is first-class.** Ranges and probabilities are shown before any directional word.
2. **Freshness is always visible.** Every number and summary has an "as of" timestamp.
3. **Evidence is one click away.** No claim without a path to its source.
4. **"No edge" is a valid answer**, displayed plainly.
5. **Calm by default.** Alerts are for material belief changes, not every tick.
6. **Nothing irreversible without approval.**

## 9. Success metrics

| Metric | Definition | Target |
|---|---|---|
| Interval coverage | Share of outcomes inside stated 80% intervals, rolling 60 trading days | Within 75–85% **[TARGET]** |
| Calibration error | Expected calibration error of scenario probabilities | Improves over baseline model **[TARGET]** |
| Tick-to-screen latency | p95 time from tick receipt to UI update | ≤ 1 s **[TARGET]** |
| Event-to-belief latency | p95 time from news/filing ingestion to belief update | ≤ 10 s **[TARGET]** |
| Market-hours availability | Share of market minutes with live data flowing | ≥ 99% **[TARGET]** |
| Answer grounding | Share of numeric claims in chat traceable to tool outputs | 100% **[TARGET]** |
| Reproducibility | Replay determinism checks passing | 100% **[TARGET]** |
| Risk-limit breaches | Orders executed that violate a configured limit | 0 **[TARGET]** |
| LLM cost | Daily LLM spend | Within configured budget **[TARGET]** |

Targets are design goals, not measured results; revise after Phase 03 and Phase 05 measurements.

## 10. Release plan

| Release | Phases | User-visible capability |
|---|---|---|
| R0 — Plumbing | 00–02 | Live prices in the browser |
| R1 — Calibrated core | 03–04 | Live belief states, forecast ranges, live screener, calibration page |
| R2 — Finance bot | 05–06 | Chat, stock deep analysis, alerts |
| R3 — Paper trading | 07 | Proposals, approvals, simulated execution |
| R4 — Live trading | 08 | Approved live orders via Kite |

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Unofficial NSE data wrappers break | Missing filings/flows data | Adapter interface, multiple sources, health checks, graceful degradation |
| Broker feed/API limits or pricing change | Reduced universe or cost | Verify in Phase 00; scaling tiers; watchlist priority |
| LLM hallucination | Wrong evidence | Structured outputs, source-quoting validation, Skeptic, no LLM numbers |
| Overconfidence | Bad decisions | Auditor, tempering, conformal intervals, no-edge flag |
| Look-ahead bias | Misleading backtests | Bitemporal data, injected clock, replay determinism tests |
| Adversarial/corrupted inputs propagate | Runaway exposure | Skeptic sensitivity checks, hard risk limits, kill switch |
| Scope/complexity overload | Project stalls | Strict phase gates; each phase delivers a working demo |
| Regulatory change | Live trading blocked | Verify SEBI rules before Phase 08; paper trading remains available |
| Credential leakage | Account compromise | Secrets manager, least privilege, audit logs |

## 12. Compliance and disclaimers

- Personal-use scope in v1. **[VERIFY]** current SEBI retail algo trading framework and broker
  requirements (algo identifiers, static IP, order-rate thresholds) before live trading.
- Respect data-source terms of use (NSE, BSE, news providers) **[VERIFY]**.
- All outputs carry a "not investment advice" disclaimer.

## 13. Open product questions

1. Stock universe for live coverage: watchlist only, Nifty 50, or Nifty 500? (Architecture scales
   to Nifty 500; default plan assumes watchlist-first.)
2. Forecast horizons: proposed 1, 5 and 20 trading days plus an intraday nowcast — confirm.
3. Scenario set: proposed `rerate / range / derate` — confirm or refine per horizon.
4. Which evidence sources are in v1 (news providers, filings, flows)?
5. Trade sizing policy and risk limits (to be set before Phase 07).
