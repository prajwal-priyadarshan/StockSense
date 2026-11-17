# Runbook: broker outage

**Symptom:** order placement fails, or the broker's order book cannot be read.

1. Activate the kill switch first, with the reason "broker outage". Nothing new should be sent while
   the broker's state is unknown.
2. Do not retry a placement by hand. A retry is only safe through the adapter, which first looks the
   order up by its tag. A manual resubmission could create a second order.
3. When the broker answers again, run reconciliation. Mismatches from the outage are expected to
   appear as `missing_order` or `order_state`. Resolve each one before trading resumes.
4. Clear the kill switch, then run `backend/scripts/pre_session_check`.

**Note:** live submission is not connected yet (see `docs/compliance.md`, A6). During paper trading
an outage of this kind does not reach the broker, but the same steps apply to the ledger.
