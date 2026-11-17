# Runbook: tenant data request (export or deletion)

**Applies when:** a user asks for a copy of their data, or asks to delete it.

**Honest status:** multi-tenancy is not built (REMAINING-WORK Area A). There are no tenants, no export job and
no deletion job. Today the system holds one user's data. This runbook is the target procedure and the interim
manual procedure.

Interim, single-user (manual):
1. Confirm the request comes from the account owner through the existing login, not by email alone.
2. Export: dump the tables holding the user's data (`app.watchlists`, `app.alert_rules`, `ledger.alerts`,
   `ledger.conversations`, `ledger.messages`, `ledger.analysis_reports`, `trading.*`) with `pg_dump --data-only
   --table=...`. Review the file for secrets before handing it over.
3. Deletion: take a `pg_dump` first, delete the rows in those tables, and record the date and what was removed.
   Broker credentials live in the environment file; remove them there.

Target (after tenancy):
1. Verify the requester is the tenant owner.
2. Export runs the export job over `TENANT_TABLES` and the tenant's object-store prefix, producing a
   machine-readable archive and a short-lived link. The action is written to the audit log.
3. Deletion marks `pending_deletion`, suspends the tenant, waits out the retention window (suggested 30
   days), hard-deletes rows and objects, destroys the tenant data key, tombstones the tenant, and runs the
   verification job that asserts zero residuals.

**Status:** written 2026-11-16, not yet walked through.
