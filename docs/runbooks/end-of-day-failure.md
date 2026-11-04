# Runbook: end-of-day run failed

**Symptom:** the scheduled `EodWorkflow` did not complete, or `replay/reports/live-<date>.md` is
missing for a trading day.

1. Check the workflow in the Temporal UI (the `temporal-ui` service in the workflows profile).
   A holiday or weekend run is recorded as skipped, which is correct.
2. Rerun the day: `uv run backend/scripts/run_eod --date YYYY-MM-DD`. The run is idempotent, so a
   rerun issues and resolves only what is missing.
3. If the daily bars for the day are not in the database, the cycle cannot issue forecasts for it.
   Run the price scout's backfill first.
4. Confirm the report and the reconciliation run for the day, then run `backend/scripts/pre_session_check`
   before the next session.
