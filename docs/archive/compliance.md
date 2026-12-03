# Compliance register (PHASE-08 Gate A and Gate B)

Status values: **Built** (code exists and is tested), **Verified** (checked against the primary
source and against a live system), **Open** (not done), **Blocked** (needs a person or an external
answer that is not in this repository). Nothing here is legal advice.

## Gate A: live trading for the owner's own account

| # | Requirement | Source | Implementation | Status |
|---|---|---|---|---|
| A1 | Algo identification registered with the broker | SEBI retail algo framework (circular SEBI/HO/MIRSD/MIRSD-PoD/P/2025/0000013, timeline extended by SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/132); see `docs/research/regulation.md` | `LiveGuards.algo_id_registered` must be true before live submission | Open. Not verified against the primary circular |
| A2 | Order placement only from a whitelisted static IP | Same circular; Kite Connect developer forum notes in `docs/research/regulation.md` | `LiveGuards.static_ip_whitelisted` | Open. The owner must confirm the whitelisting |
| A3 | Order-rate thresholds respected | Circular; TRD §12 `RISK_MAX_ORDERS_PER_MIN` (marked [VERIFY]) | `order_rate` Risk Warden rule, default 10 per minute | Built, threshold unverified |
| A4 | Algo orders tagged for traceability | Circular (identification of the algo provider) | `broker_tag` derived from the client order id | Built and tested against a fake client only |
| A5 | Kill switch halts new orders and cancels open ones | TRD §12, PHASE-07 §6.6 | `KillSwitch`, `OrderBook.cancel_open`, `cancel_open_orders` | Built and tested. Not exercised on a live account |
| A6 | Live mode refuses to start when a guard fails | PHASE-08 §9 | `LiveGuards.failures()` | Built and tested. Not wired into submission, which stays on the simulator |
| A7 | Pre-session checklist refuses to report ready on a failure | PHASE-08 §9 | `run_checklist` and `backend/scripts/pre_session_check` | Built and run against the live database; currently NOT READY (yesterday's bar missing) |
| A8 | A network failure after placement never duplicates an order | PHASE-08 §9 | `LiveBroker.place` looks up by tag after an ambiguous failure | Built and tested against a fake client |
| A9 | Duplicate and out-of-order broker updates are idempotent | PHASE-08 §9 | `UpdateLedger` | Built and tested |
| A10 | L1 order placed, updated, filled and reconciled end to end | PHASE-08 §9 | Not run | Open. Requires a live account and a deliberate decision by the owner |
| A11 | Reconciliation catches a manual trade outside StockSense | PHASE-08 §9 | `reconcile_positions` compares ledger fills with stored positions; no broker-side source yet | Partly built. Broker-side comparison is not connected |
| A12 | Runbooks written and walked through once | PHASE-08 §9 | `docs/runbooks/` | Written. Not walked through |

## Gate B: serving the product to other people

Gate B is not started. Several items need answers that this repository cannot provide.

| # | Requirement | Source | Status |
|---|---|---|---|
| B1 | Registration requirements for serving beliefs, forecasts, screeners or proposals to third parties | PRD §regulatory caveat, V15 | Blocked: needs a qualified Indian securities lawyer |
| B2 | Data-protection obligations | V16 | Blocked: needs privacy counsel |
| B3 | Data-source terms for a product served to third parties (NSE-derived data, Angel One, news) | V17, V5, V7 | Open; personal-use terms only so far |
| B4 | Broker API terms for many users' accounts | V18 | Blocked: needs the broker's written answer |
| B5 | Backups, point-in-time recovery and a completed restore drill | V19 | Open |
| B6 | Multi-tenant isolation (tenant table, row-level security, quotas, cost attribution, support sessions, export and deletion) | `docs/MULTI-TENANCY.md` | Open. Not built. The system is single-user |
| B7 | Terms of service, privacy policy and risk disclosure | PHASE-08 §9 | Open |

## What this means in practice

- The system can paper trade. Every order goes to the simulator.
- Live trading cannot be enabled by configuration alone. Each guard in A1 to A3 needs a recorded,
  verified answer, and the owner must make the decision in A10.
- Nothing in the repository should be offered to anyone other than the owner until every Gate B
  item is closed.
