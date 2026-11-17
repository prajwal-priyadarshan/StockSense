# Runbook: stuck order

**Symptom:** an order stays in `approved` or `submitted` with no fill and no cancel for longer than
expected, or the order list and the broker's order book disagree.

1. Do not resubmit by hand. A second submission can create a duplicate order. Resubmission is safe only
   through the live adapter, which first looks the order up by its tag (`broker_tag(client_order_id)`).
2. Read the order and its transition history: `GET /v1/orders/{client_order_id}`.
3. Compare with the broker's order book, searching by the order's tag.
   - Broker has it and it is filled or cancelled: the update was missed. Apply the broker state through
     the update ledger (it is idempotent) rather than editing a row.
   - Broker has no record: the submission may have been lost. Check again after a minute, then cancel the
     order in the ledger through the OMS and re-propose if it is still wanted.
   - Broker has it open and it is still wanted: leave it, or cancel it at the broker and in the ledger.
4. Run reconciliation. Resolve any `order_state` or `missing_order` mismatch before trading resumes
   (`reconciliation-mismatch.md`).
5. If more than one order is stuck, or you cannot tell the state, activate the kill switch first
   (`kill-switch.md`).

**Note:** live submission is not connected yet (`docs/compliance.md`, A6). In paper trading, a stuck order
means a ledger or workflow fault: check the Temporal UI for a failed or waiting `TradeProposalWorkflow`.

**Status:** written 2026-11-16, not yet walked through.
