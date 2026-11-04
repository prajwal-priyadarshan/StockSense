# Runbook: reconciliation mismatch

**Symptom:** the end-of-day run or the pre-session check reports "mismatches open", and the kill
switch was switched on with the reason "reconciliation found N mismatch(es)".

1. Read the mismatches: `SELECT mismatches FROM trading.reconciliations ORDER BY known_time DESC
   LIMIT 1;`. A `position` mismatch means the stored position differs from the position rebuilt from
   fills. A `missing_order` or `unknown_order` means an order exists on one side only.
2. Do not clear the kill switch yet. Find the cause first:
   - A stored position that does not match its fills usually means a write was made outside the
     fill path. Check `trading.fills` against `trading.positions` for that symbol.
   - An order with no broker record means a submission may have been lost. Check the broker's order
     book for the order's tag (`broker_tag(client_order_id)`) before anything is sent again.
3. Correct the ledger only through a recorded action, never by editing a row to make the check pass.
4. Run reconciliation again and confirm it reports clean.
5. Clear the kill switch with the password, and run `backend/scripts/pre_session_check`.
