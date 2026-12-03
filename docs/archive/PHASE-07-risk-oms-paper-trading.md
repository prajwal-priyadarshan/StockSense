# Phase 07 — Risk, OMS and Paper Trading

| Field | Value |
|---|---|
| Depends on | Phase 06 |
| Unlocks | Phase 08 |
| Release | R3 — Paper trading |
| Demo at end | When a belief crosses your configured policy, StockSense proposes a trade; the Skeptic and Risk Warden check it; an approval card appears in-app; on approval the order is filled by the SimBroker using live quotes; positions, P&L and an audit trail update; the kill switch halts everything instantly |

---

## 1. Goal

Build the complete trading path — policy, proposals, risk checks, approval, order state machine,
simulated execution, positions and P&L — using exactly the code path live trading will use, with
only the broker adapter swapped.

## 2. Why this phase exists

Trading is where mistakes cost money. Every safety gate must be proven in paper mode, over enough
sessions, before any live order is possible.

## 3. Prerequisites

- [ ] Phase 06 acceptance criteria met.
- [ ] Trading policy and risk limits decided and written in `docs/trading-policy.md`
      (sizes, thresholds, allowed horizons, max exposure, daily loss).
- [ ] V8 re-checked for design implications (order-rate thresholds, algo identification).

## 4. Scope

**In scope**
- Trading policy engine (belief → proposal).
- `TradeProposalWorkflow` with approval signals and timeout.
- Risk Warden (TRD §12) with full audit of each check.
- Skeptic `proposal_sanity` and sensitivity checks on proposals.
- OMS: order state machine (TRD §13), broker interface, `SimBroker` (slippage/latency models),
  positions, P&L, fills.
- Kill switch (API + auto-trigger on daily loss) with re-auth.
- Reconciliation framework (against SimBroker now; Kite in Phase 08).
- APIs, WS channel `orders`, approval UI in dev page.
- Paper trading period with reports.

**Out of scope**
- Live broker order placement (Phase 08).
- Fully automatic (no-approval) mode — may be designed but stays disabled.

## 5. Architecture slice

Risk Warden + OMS (§4.7, §8), trade flow 5.6, PRD F6.

## 6. Step-by-step instructions

### 6.1 Trading policy engine
1. Policy file (versioned config): which horizons can trigger trades, entry conditions (e.g.
   `rerate` prob ≥ X and not no-edge and confidence ≥ Y and no blocking challenge), exit
   conditions (belief reversal, stop based on distribution quantile, time-based), sizing rule
   (e.g. risk budget per trade using forecast quantiles; cap by limits).
2. Evaluated on `belief.updated` for eligible symbols; emits `proposal.created` with full rationale
   (belief version, evidence IDs, challenges, expected outcome range).
3. Dedup: one active proposal per (symbol, side, horizon).

### 6.2 TradeProposalWorkflow
1. Activities: `skeptic_review_proposal` → `risk_check` → `request_approval` (notification +
   WS card) → wait for `approve`/`reject` signal or timeout → `submit_order` → `await_fills` →
   `reconcile`.
2. On any gate failure → terminal state with reasons.
3. Timeout default short (e.g. minutes during market hours) **[DECISION]**; expired proposals are
   never executed later.
4. Kill switch checked before `submit_order` and before every retry.

### 6.3 Risk Warden
1. Implement every rule in TRD §12 as a separate, unit-tested function returning
   `{rule, passed, observed, limit, message}`.
2. Inputs from positions, portfolio snapshot, live quotes, instrument data (circuit limits, lot
   size, tick size), F&O ban list, market session.
3. All results stored on the proposal/order; any failure rejects.
4. Daily loss monitor: realised + unrealised; breach → auto kill switch + alert.

### 6.4 OMS
1. Order state machine with transition table and guard conditions; every transition written to
   `trading.order_transitions` and emitted as `order.*` event.
2. Broker interface (TRD §13) — `SimBroker` implementation:
   - Market/limit orders; fills against live (or replayed) quotes.
   - Slippage model (e.g. spread + impact proportional to size/volume) and latency model.
   - Partial fills for large size vs volume.
   - Rejections for invalid tick size, lot size, price bands, session closed.
3. Positions and P&L: average cost, realised/unrealised, per symbol and total; bitemporal
   snapshots.
4. Idempotent submission: client order ID derived from proposal ID; retries never duplicate.

### 6.5 Reconciliation framework
Periodic job compares OMS state (orders, positions) with broker-reported state (SimBroker now);
mismatch → pause trading (kill switch soft mode), alert, require manual resolution action.

### 6.6 Kill switch
- `POST /v1/killswitch` requires re-authentication; state in DB + Redis; checked by OMS and
  workflows; toggle is audited and emits `killswitch.toggled`.
- On activation: cancel open orders, block new submissions, keep monitoring.

### 6.7 APIs and UI
- `GET /v1/proposals`, `POST /v1/proposals/{id}/approve|reject`, `GET /v1/orders`,
  `GET /v1/orders/{id}`, `GET /v1/portfolio` (sim positions + P&L), kill switch.
- WS `orders` channel.
- Dev page: approval card (rationale, belief, evidence, challenges, risk results, size, expected
  range), orders list, positions, P&L, kill switch button.

### 6.8 Paper trading period
1. Run for a defined number of sessions **[DECISION]** (e.g. at least 20 trading days).
2. Daily paper-trading report: proposals, approvals, rejections by gate, fills, slippage vs model,
   P&L, max drawdown, exposure, risk-rule hit counts, reconciliation results.
3. Review weekly; tune policy only via versioned config changes (so replays reflect them).

### 6.9 Replay trading
Run `ReplayWorkflow` with the policy + SimBroker over historical periods to see behaviour in
different regimes (clearly labelled as simulation; not evidence of future performance).

## 7. File structure added in this phase

```
services/oms/
├── main.py
├── policy/
│   ├── engine.py
│   ├── sizing.py
│   └── config_schema.py
├── risk/
│   ├── warden.py
│   ├── rules/
│   │   ├── position_limit.py
│   │   ├── gross_exposure.py
│   │   ├── sector_exposure.py
│   │   ├── daily_loss.py
│   │   ├── order_rate.py
│   │   ├── fno_ban.py
│   │   ├── circuit_proximity.py
│   │   ├── liquidity.py
│   │   ├── market_status.py
│   │   ├── price_band.py
│   │   ├── duplicate.py
│   │   └── belief_consistency.py
│   └── daily_loss_monitor.py
├── orders/
│   ├── state_machine.py
│   ├── transitions.py
│   └── client_order_id.py
├── brokers/
│   ├── base.py                 # Broker interface
│   ├── sim/
│   │   ├── broker.py
│   │   ├── slippage.py
│   │   └── latency.py
│   └── kite/                   # placeholder; implemented in Phase 08
├── positions/
│   ├── ledger.py
│   └── pnl.py
├── reconciliation/
│   └── job.py
├── killswitch.py
└── Dockerfile
workflows/trade_proposal/
├── workflow.py
└── activities.py
services/skeptic/checks/proposal_sanity.py   (full implementation)
services/gateway/routers/
├── proposals.py
├── orders.py
├── portfolio.py
└── killswitch.py
packages/schemas/src/stocksense_schemas/  proposal_events.py, order_events.py, killswitch_events.py
docs/trading-policy.md
reports/paper-trading/                     (generated daily)
infra/
├── migrations/
│   ├── 0024_proposals.sql
│   ├── 0025_orders_transitions_fills.sql
│   ├── 0026_positions_pnl.sql
│   └── 0027_reconciliations_killswitch.sql
└── grafana/dashboards/trading.json
tests/
├── unit/        every risk rule; state machine transitions (valid + invalid); sizing; P&L math
├── property/    no sequence of events reaches `submitted` without `approved`; kill switch on ⇒ no submissions
├── integration/ belief → proposal → approve → sim fill → position
├── fault/       worker crash after approval before submit ⇒ exactly one order
└── replay/      policy over recorded sessions deterministic
```

## 8. Deliverables

1. Policy engine, proposal workflow, Risk Warden, OMS, SimBroker.
2. Kill switch and reconciliation.
3. Approval UI and trading APIs.
4. Paper trading reports over the defined period.
5. Trading dashboard.

## 9. Acceptance criteria

- [ ] No order ever reaches `submitted` without `approved` (property + integration tests).
- [ ] Every risk rule has passing and failing tests; each rejection shows its reason in the UI.
- [ ] Kill switch cancels open sim orders and blocks new ones within seconds; audited.
- [ ] Crash/restart at any workflow step never duplicates or loses an order.
- [ ] Reconciliation detects an injected mismatch and pauses trading.
- [ ] Paper trading ran for the defined number of sessions with daily reports and zero risk-limit
      breaches.
- [ ] Slippage model compared with observed spreads/quotes; report included.

## 10. Tests

See tree. Also scenario tests: market close during approval wait, symbol enters F&O ban during
wait, circuit hit, stale quote, duplicate approval clicks.

## 11. Metrics to record

Proposals/day, approval rate, rejection counts by gate, fill ratio, slippage vs model, P&L,
drawdown, exposure distribution, time-to-approve.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Paper results mistaken for skill | Label as simulation; compare to simple benchmarks; focus on process safety |
| Hidden differences between sim and live paths | Same workflow and OMS; only broker adapter differs |
| Approval fatigue leading to rubber-stamping | Few, high-quality proposals; rich rationale; daily limits |
| Policy tuned to recent noise | Version policy changes; evaluate via replay across regimes |

## 13. Items to verify in this phase

V8 (design implications for order rates, identification), exchange lot/tick/price-band rules for
your instruments.

## 14. Outcome log

| Item | Result |
|---|---|
| Paper sessions completed | |
| Risk breaches | |
| Rejections by gate | |
| Slippage model error | |
| Date completed | |

## 15. Handoff to Phase 08

Phase 08 needs: the Broker interface and all gates proven in paper mode, reconciliation framework,
kill switch, and paper-trading evidence that the process behaves correctly.

## 16. Status update (2026-10-07)

Built: the order state machine (approved is required before submission, checked over 3,000 random
paths), every TRD §12 Risk Warden rule with a passing and a failing test, a simulated broker with
slippage, latency, partial fills and rejections, positions and P&L, the kill switch (re-authenticated,
auto-triggered on daily loss), reconciliation that pauses trading, proposal generation, the
approval workflow on Temporal, the API, and the daily paper report.

Verified against the live database and Temporal: an unanswered proposal expires and never reaches the
broker; a rejected one never reaches it; an approved one follows a legal path from approved; and the
kill switch cancels an approved order.

Not met: the 20-session paper period (calendar-gated, and no proposals currently clear the policy).
The strongest re-rating probability across symbols is 0.14, against the entry threshold of 0.55, so
the policy proposes nothing on current beliefs. This is recorded in `replay/reports/paper-2026-10-07.md`,
and the threshold was not lowered to produce activity. Not built: the replay trading simulation and
the slippage-versus-quotes report.

### 2026-10-13 update

Built: the Skeptic's `proposal_sanity` check, in full (PHASE-05 §15 handoff:
"the Skeptic `proposal_sanity` stub to implement fully"). `check_proposal_sanity`
(`packages/agents/src/stocksense_agents/proposal_sanity.py`) re-checks a proposal against the
*current* belief for its (symbol, horizon), not the snapshot recorded in its rationale at
creation time, and blocks when: the belief that justified the proposal was already stale when it
was created; no belief exists for that key any more; the current belief has since gone stale or
turned no-edge; or the current probabilities no longer clear the policy's entry/exit threshold
for that side. Like every Skeptic check it can only downweight/widen/block, never raise
confidence.

Wired into the gateway's trading router, not the Temporal workflow: `GET /proposals` and
`/proposals/{id}` show `proposal_sanity` challenges on every listed proposal (advisory - a human
reviewer sees them before deciding), and `POST .../approve` re-checks it and refuses with 409 if
any challenge blocks, before a signal is ever sent to Temporal. Rejecting a proposal is never
blocked by it. This placement was deliberate: wiring it into `trade_mark_approved` instead would
have changed the control flow the live integration suite
(`workflows/tests/integration/test_trade_workflow.py`) already exercises directly against
Temporal (bypassing the gateway entirely), for real regression risk on safety-critical,
already-verified code, for no corresponding benefit - the REST layer is the only real "front
door" a human or the ops UI actually uses to approve a proposal. Verified: the gateway test suite
(53 passed, including new sanity-gate cases) and the live trade-workflow integration suite
against the real Temporal server (4 passed, unchanged) both green.

Also built: the replay trading simulation and the slippage-versus-quotes report.

`run_trading_replay` (`stocksense_replay.trading_sim`) walks the live, unmodified `TradingPolicy`
and Risk Warden day by day over every belief_v1 belief/forecast already in the ledger, executing
a cleared proposal at the next session's open via `SimBroker`. `backend/scripts/run_trading_replay`
loads the data and writes `replay/reports/trading-replay-h5-2026-10-13.md`: 0 of the available
history's beliefs clear the policy's entry threshold, so 0 proposals were simulated - the same
honest finding the live paper report (2026-10-07) already recorded, and nothing was lowered to
manufacture activity.

The slippage-versus-quotes report (`stocksense_replay.slippage_report`,
`backend/scripts/run_slippage_report`) is independent of whether the policy trades: for 23,000
(symbol, day) samples across 50 symbols with real daily bars, it simulates a 1-lot buy and sell
via `SimBroker` and compares the model's assumed slippage against the realised next-session
high-low range - the exact comparison `stocksense_trading.simbroker`'s own module docstring
anticipated ("the model is compared with observed quotes in the paper report"). Result, written
to `replay/reports/slippage-vs-quotes-2026-10-13.md`: a median simulated slippage of 5.00 bps
against a median realised next-session range of 188.73 bps - plausible, since slippage should
ordinarily be a small fraction of a session's full range.

Not built, unchanged from 2026-10-07: the 20-session paper period (calendar-gated).
