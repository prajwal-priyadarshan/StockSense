# ADR 0022: Live order path: Angel One first, Kite as optional adapter

Status: superseded by ADR 0023 (StockSense places no orders)
Date: 2026-11-16

Context: Kite Connect costs Rs 500 per month, which the owner cannot pay. Angel One SmartAPI is free and is
already the market-data default (ADR-0012). The current live adapter protocol (`KiteLike`) has only
`place_order`, `orders` and `cancel_order`.

Decision: Build the live order adapter against **Angel One SmartAPI**, behind the provider-neutral broker
interface (`place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`, `get_positions`,
`get_holdings`). Keep Kite as an optional adapter that can be enabled by anyone holding a paid plan.

Conditions: method names and parameters are verified against the SDK's current documentation before use; order
types, validity and product types map explicitly, and unsupported combinations are rejected before sending;
unclassified errors fail closed. Nothing is placed live until Gate A (compliance register and L0 to L3
staging in PHASE-08) is satisfied.

Alternatives considered: Kite only (paid); Dhan, Groww, Upstox (unreviewed).

Consequences: PHASE-08, TRD and README references to "Kite" for orders must say "broker adapter".
