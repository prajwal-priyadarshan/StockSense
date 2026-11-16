# stocksense_trading

StockSense trading core (PHASE-07): pure logic with no broker or database access. Live order
placement is out of scope here and belongs to Phase 08.

Location: `backend/packages/trading` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `broker_updates.py` | Broker status updates arrive late, out of order, and more than once (PHASE-08 §9). Each update carries a unique id, and an update is applied at most once. An... |
| `killswitch.py` | The kill switch (PHASE-07 §6.6). Activation needs a fresh re-authentication, is audited with a reason, and blocks new submissions. A daily loss beyond its li... |
| `live.py` | Live broker adapter and its guards (PHASE-08 §6, Gate A). This is built and tested against a fake client, but it is not wired into the submission path: the w... |
| `oms.py` | The order management system (TRD §13, PHASE-07 §6.4). Orders move only through the state table. Submission is refused unless the order is approved and the ki... |
| `policy.py` | The trading policy: from a belief to a sized proposal (PHASE-07 §6.1). It is versioned, so a change to the policy shows up in the replay that uses it. |
| `positions.py` | Positions and P&L with average-cost accounting (PHASE-07 §6.4.3). Fills are the only input, so replaying the same fills always gives the same positions and P&L. |
| `reconcile.py` | Reconciliation (PHASE-07 §6.5). The OMS's view of orders and positions is compared with what the broker reports. A mismatch pauses trading until a person res... |
| `risk.py` | The Risk Warden (TRD §12, PHASE-07 §6.3). Every rule is a separate function that returns a result with the observed value and the limit, so a rejection alway... |
| `simbroker.py` | A simulated broker (TRD §13, PHASE-07 §6.4.2). It fills against the quote it is given, applies a slippage model and a latency model, splits large orders into... |
| `state.py` | The order and proposal state machine (TRD §13). Every transition is an explicit table entry, so an order cannot reach `submitted` unless it went through `app... |

## Tests

From `backend/`:

```bash
uv run pytest packages/trading/tests
```

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
