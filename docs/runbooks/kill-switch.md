# Runbook: kill switch

**When:** trading must stop now (a bad fill pattern, a suspected data fault, or a loss you do not
want to continue).

1. Activate it with a reason and the password, through `POST /v1/killswitch`. The API asks for the
   password again on purpose, so a stolen session cannot switch trading off or on.
2. The request cancels every approved order that has not been sent, and every resting order. The
   response lists the orders it cancelled.
3. Check `GET /v1/orders`. Every order should be `cancelled`, `filled`, or `reconciled`. None should
   be `approved` or `submitted`.
4. Read the audit trail in `trading.killswitch_audit`.

**To resume:** fix the cause first. Then clear the switch with the same endpoint and `active: false`,
also with the password. Run `backend/scripts/pre_session_check` before the next session.

**The automatic trigger:** a daily loss beyond `RiskLimits.max_daily_loss` (a code constant, currently Rs 25,000; see `docs/trading-policy.md`) switches it on from the
proposal step, with `by = system`. Do not clear an automatic switch until the loss has been
explained.
