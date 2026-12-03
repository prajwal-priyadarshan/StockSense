# Runbook: database recovery

**Symptom:** Postgres will not start, data is corrupt, or an operator error (a bad migration or delete)
needs to be undone.

**Honest status:** there is **no backup or point-in-time recovery configured** (REMAINING-WORK X-10, I-25).
The only copy of the data is the `postgres_data` Docker volume. Until backups exist, recovery from volume loss
means rebuilding from sources, which loses anything not reproducible (forecast ledger, paper-trading records).

What can be rebuilt: market bars (price scout backfill), features, forecasts for past dates (EOD replay),
beliefs (EOD job). What cannot: paper-trading history, alerts raised, chat history, and the live-only
forecast ledger as issued.

Steps for a service that will not start:
1. `docker compose -f infra/compose/docker-compose.infra.yml logs postgres`. Disk full and a corrupt WAL are
   the usual causes.
2. Free disk space or fix the reported error, then restart. Do not delete the volume.
3. Run `make migrate`; migrations are idempotent and record what has been applied.

Steps after data loss with a backup (once backups exist): stop writers, restore the base backup, replay WAL to
a chosen time, run `make migrate`, run the isolation suite, then check
`make status` and `GET /v1/system/status` (every service ready, feed connected in market hours).

Before any go-live: configure `pg_basebackup` with WAL archiving to the object store, record RPO and RTO,
and complete a timed restore drill. Until then, take a manual `pg_dump` before every migration and every
risky operation.

**Status:** written 2026-11-16. Cannot be fully walked through until backups exist.
