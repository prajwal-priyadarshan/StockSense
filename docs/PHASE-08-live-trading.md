# Phase 08 — Live Trading

| Field | Value |
|---|---|
| Depends on | Phase 07 |
| Unlocks | Ongoing operation and improvement |
| Release | R4 — Live trading |
| Demo at end | An approved proposal places a real, small order through Kite; the order's lifecycle is tracked through broker updates; positions reconcile with the broker; the kill switch cancels real open orders; all compliance items are documented |

---

## 1. Goal

Connect the proven trading path to the real broker, safely: Kite broker adapter, order-update
handling, reconciliation against real positions, compliance requirements, staged go-live with
tiny sizes, and operational runbooks.

## 2. Why this phase exists

This is the only phase where software actions have direct financial consequences. It is deliberately
last, small, and gated by verification of regulations and broker requirements.

## 3. Prerequisites

- [ ] Phase 07 acceptance criteria met, including the full paper-trading period with zero breaches.
- [ ] **V8 fully verified and documented**: current SEBI retail algo framework as it applies to
      your personal use, and Zerodha's current requirements (e.g. algo identification, static IP
      registration, order-rate thresholds) **[VERIFY]**.
- [ ] V1–V3 re-checked (order APIs, rate limits, token lifecycle).
- [ ] Written go-live plan and rollback plan reviewed.
- [ ] Live risk limits set far below paper limits for the initial stage.

## 4. Scope

**In scope**
- `KiteBroker` adapter implementing the Broker interface.
- Order update ingestion (postbacks/WebSocket order updates or polling) **[VERIFY]** mechanism.
- Real reconciliation of orders, positions and holdings.
- Compliance implementation per V8 findings (network egress, identifiers, rate limits).
- Environment separation: `live` config, separate credentials, confirmation guards.
- Staged go-live, runbooks, incident procedure.

**Out of scope**
- Automatic (no-approval) execution. It remains disabled unless a separate ADR, review and
  extended evidence justify it.
- Derivatives execution.

## 5. Architecture slice

OMS broker adapters (§4.7), trading safety (§8), security (§12), failure modes (§13).

## 6. Step-by-step instructions

### 6.1 Compliance implementation
1. Translate `docs/research/regulation.md` (updated) into concrete requirements, e.g.:
   - Network: static egress IP if required; registered with the broker.
   - Identification: any algo/order tagging the broker requires.
   - Order-rate thresholds: set `RISK_MAX_ORDERS_PER_MIN` well below any regulatory threshold.
   - Record-keeping: order audit trail retention.
2. Write `docs/compliance.md` listing each requirement, source, and how it's met.
3. Add automated checks (e.g. egress IP check at startup in `live` mode; refuse to start if wrong).

### 6.2 KiteBroker adapter
1. Implement `place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`,
   `get_positions`, `get_holdings` using the official SDK **[VERIFY]** method names and parameters
   in current docs.
2. Map OMS order types/validity/product types to broker equivalents; reject unsupported combos
   before sending.
3. Client-side rate limiting and retry rules: never auto-retry a `place_order` whose outcome is
   unknown — query order status first (prevents duplicates).
4. Error taxonomy: network error (status unknown) vs broker rejection vs validation error; each
   maps to OMS transitions.
5. Tag orders with a StockSense client order ID where the broker supports it **[VERIFY]**.

### 6.3 Order updates
1. Subscribe to broker order updates (WebSocket or postback) **[VERIFY]**; fall back to polling.
2. Translate updates into OMS transitions; handle out-of-order and duplicate updates idempotently.
3. Latency and gap monitoring for order updates.

### 6.4 Reconciliation (live)
1. Every N minutes during session and at close: compare OMS orders/positions with broker
   orders/positions/holdings.
2. Any mismatch → soft kill (no new orders), alert, record in `trading.reconciliations`, require
   manual resolution (resolve action is audited).
3. Also detect manual trades you place outside StockSense and import them as external positions so
   exposure checks stay correct.

### 6.5 Environment guards
1. `live` mode requires: explicit config flag, separate credential set, startup confirmation that
   prints limits and target account, and passing compliance checks.
2. Dev/replay environments physically cannot load live credentials.
3. UI clearly shows LIVE vs PAPER mode on every trading surface.

### 6.6 Staged go-live
| Stage | Condition to enter | Limits |
|---|---|---|
| L0 — Dry run | All above done | Live adapter in "shadow" mode: builds broker requests, logs them, does not send; compare with SimBroker |
| L1 — Single tiny order | L0 clean for several sessions **[DECISION]** | One order, minimum size, manually triggered proposal |
| L2 — Tiny sizes | L1 fully reconciled | Very small per-trade and daily limits |
| L3 — Normal limits | Defined number of clean sessions, no incidents **[DECISION]** | Policy limits from `trading-policy.md` |

Any incident returns to the previous stage.

### 6.7 Runbooks
Write `docs/runbooks/`:
- `token-expired.md`, `feed-down.md`, `reconciliation-mismatch.md`, `stuck-order.md`,
  `kill-switch.md`, `llm-outage.md`, `database-recovery.md`, `incident-template.md`.

### 6.8 Monitoring for live
Alerts on: any broker rejection spike, order-update gaps, reconciliation mismatch, daily loss
approaching limit, kill switch toggles, compliance-check failures, token expiry approaching.

## 7. File structure added in this phase

```
services/oms/brokers/kite/
├── broker.py
├── mapping.py              # OMS ↔ broker order types, products, validity
├── errors.py               # error taxonomy
├── rate_limit.py
└── order_updates.py        # WS/postback/polling ingestion
services/oms/reconciliation/
├── live_job.py
└── external_positions.py
services/oms/guards/
├── environment.py          # live-mode startup guards
└── compliance_checks.py    # e.g. egress IP verification
docs/
├── compliance.md
├── go-live-plan.md
├── rollback-plan.md
└── runbooks/
    ├── token-expired.md
    ├── feed-down.md
    ├── reconciliation-mismatch.md
    ├── stuck-order.md
    ├── kill-switch.md
    ├── llm-outage.md
    ├── database-recovery.md
    └── incident-template.md
infra/
├── compose/docker-compose.live.yml
└── grafana/dashboards/live-trading.json
tests/
├── unit/        mapping, error taxonomy, rate limiter, update idempotency
├── integration/ KiteBroker against a mocked broker API (recorded responses)
├── fault/       network drop after place_order → status query, no duplicate
└── shadow/      L0 comparison reports
```

## 8. Deliverables

1. `KiteBroker` adapter with order updates and error taxonomy.
2. Live reconciliation including external positions.
3. Compliance document and automated guards.
4. Staged go-live completed to at least L2, with reports.
5. Runbooks and live monitoring.

## 9. Acceptance criteria

- [ ] `docs/compliance.md` lists every requirement from V8 with source and implementation.
- [ ] Live mode refuses to start if any guard fails.
- [ ] L0 shadow mode shows broker requests identical in intent to SimBroker decisions.
- [ ] A network failure after `place_order` never results in a duplicate order (fault test with
      mocked API).
- [ ] L1 order placed, updated, filled and reconciled end to end.
- [ ] Kill switch cancels real open orders (tested at L1/L2 with a far-from-market limit order).
- [ ] Reconciliation catches a manual trade placed outside StockSense and imports it.
- [ ] All runbooks written and walked through once.

## 10. Tests

See tree. Plus a pre-session checklist automated as a job: token valid, feed connected, compliance
guards pass, limits loaded, kill switch off, reconciliation clean.

## 11. Metrics to record

Order acknowledgement latency, rejection reasons, reconciliation results, slippage live vs sim,
incidents and time to resolve.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Duplicate orders on retries | Status-query-before-retry; idempotent client IDs |
| Regulatory non-compliance | V8 verified; guards; conservative rate limits |
| Sim/live divergence | Shadow mode; slippage comparison |
| Credential compromise | Separate live credentials; secrets manager; audit |
| Complacency after early success | Staged limits; incident → step back a stage |

## 13. Items to verify in this phase

V1, V2, V3, V8 (all re-verified at go-live date), order-update mechanism, SDK method signatures.

## 14. Outcome log

| Item | Result |
|---|---|
| Compliance requirements implemented | |
| Stage reached | |
| Incidents | |
| Live vs sim slippage | |
| Date completed | |

## 15. After Phase 08 — ongoing operation

- Weekly: calibration review, reliability weights review, cost review, alert quality review.
- Monthly: model retraining evaluation via promotion gate; policy review via replay.
- Quarterly: re-verify broker and regulatory requirements; dependency upgrades.
- Backlog candidates: full frontend, mobile client, more evidence sources, universe tier upgrade,
  options data as evidence, multi-user (requires new PRD).
