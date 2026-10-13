# StockSense trading replay report

Walk-forward replay of the live trading policy (horizon 5 sessions) over 50 symbols with belief_v1 forecasts, using the unmodified entry/exit thresholds - nothing here was lowered to produce trades.

- Proposals evaluated: 0
- Filled or partially filled: 0
- Rejected by risk: 0
- Never crossed its limit (stayed open): 0
- Realised P&L: 0.00
- Unrealised P&L (at the last available close): 0.00
- Open positions at the end of the replay: 0

No belief cleared the policy's entry threshold over this history, so the simulation proposed nothing. This matches the live paper-trading finding (`replay/reports/paper-2026-10-07.md`): current beliefs' re-rating/de-rating probabilities have not reached the policy's 0.55/0.40 thresholds.
