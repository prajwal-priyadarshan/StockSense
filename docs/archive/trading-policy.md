# Trading policy and risk limits

Source of truth is the code: `backend/packages/trading/src/stocksense_trading/policy.py` and `risk.py`.
This file records the values in force on 2026-11-16 so a change is visible in review. If the code and this
file disagree, the code wins and this file is wrong: fix it in the same change.

Scope: **paper trading only.** No live order has ever been placed. Limits for live stages (L0 to L3 in
PHASE-08) are not set yet and must be far below the paper limits (REMAINING-WORK I-22).

## Policy `policy-v1`

Long-only. One proposal per (symbol, side, horizon).

| Parameter | Value | Meaning |
|---|---|---|
| `horizons` | 5 | Only the 5-session belief is traded |
| `min_rerate_probability` | 0.55 | Buy only when P(re-rating) is at least this and the symbol is not held |
| `min_derate_probability_to_exit` | 0.40 | Sell a held position when P(de-rating) reaches this |
| `min_total_weight` | 0.5 | Total evidence weight must be at least this |
| `risk_budget_per_trade` | Rs 5,000 | Loss at the belief's 10% quantile for the position size |
| `max_notional_per_trade` | Rs 2,00,000 | Cap on position value |

A proposal is never made when the belief is `no_edge` or when any Skeptic challenge has action `block`.

**Sizing:** quantity = risk budget divided by per-share loss at the 10% quantile, capped by notional, rounded
down to whole lots. Zero lots means no proposal.

**Known consequence:** on the data run so far the strongest re-rating probability is about 0.14, far below
0.55, so the policy proposes nothing. Do not lower the threshold to create activity (PHASE-07). Improve the
beliefs first (REMAINING-WORK E-36, E-37).

## Risk Warden limits `RiskLimits`

Every proposal must pass all twelve rules; any one failing blocks it. These are code constants today, not
per-tenant settings (REMAINING-WORK H-03).

| Rule | Limit |
|---|---|
| `max_position_value` | Rs 2,00,000 |
| `max_gross_exposure` | Rs 10,00,000 |
| `max_sector_exposure` | 35% of gross |
| `daily_loss` | Rs 25,000 (also triggers the automatic kill switch) |
| `order_rate` | Fewer than 10 orders in the last minute |
| `fo_ban` | Symbol must not be on the F&O ban list |
| `circuit_proximity` | Price more than 2% from the nearest circuit limit |
| `liquidity` | Quantity at most 2% of average daily volume |
| `market_status` | Session 09:15 to 15:30 IST |
| `price_band` | Limit price within 5% of the last price |
| `duplicate_detection` | No identical order within 60 seconds |
| `belief_consistency` | Belief is actionable and its top scenario is re-rating or de-rating |

Not implemented yet (TRD §12): "tenant trading enabled" and "platform kill switch off" (need tenancy).

## Kill switch

Activating or clearing it needs a fresh re-authentication and is audited in `trading.killswitch_audit`. A
daily loss beyond the limit activates it automatically with `by = system`.

## Changing this policy

Policy and limits change only through a commit that updates the code, the version string if the policy
changed, and this file. Weekly paper review may tune values only that way (REMAINING-WORK H-18).
