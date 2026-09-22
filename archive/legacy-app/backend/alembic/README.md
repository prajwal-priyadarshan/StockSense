# Migrations

Alembic manages schema changes for the Postgres deployments (Docker / Render).
The connection string comes from the app's own settings (`DATABASE_URL`,
falling back to `SQLITE_URL`) via `alembic/env.py` — there's nothing to
configure separately in `alembic.ini`.

## Local SQLite dev

Nothing to do. `main.py` still calls `Base.metadata.create_all()` on startup
whenever `DATABASE_URL` resolves to a `sqlite://` URL, so a fresh clone just
works with zero setup. Migrations are not required (and `alembic upgrade`
against SQLite works fine too, e.g. to sanity-check a new revision, but it's
not part of the normal local workflow).

## Postgres (Docker Compose / Render)

Postgres is **not** auto-created. Run migrations before or as part of
deploying:

```bash
cd backend
alembic upgrade head
```

- Docker Compose: the `backend` service's entrypoint runs this before
  `uvicorn` starts (see `backend/Dockerfile`).
- Render: configured as the Blueprint's `preDeployCommand` in
  `backend/render.yaml`, so it runs once per deploy before the new instance
  serves traffic.

## Adding a schema change

1. Edit `backend/models.py`.
2. `cd backend && alembic revision --autogenerate -m "add whatever"`.
3. **Read the generated file.** Autogenerate misses some things entirely —
   column *renames* show up as a drop + add (data loss), and it won't detect
   server-side data backfills you need to run alongside a migration (see
   `ENHANCEMENT_PLAN.md` §4.5's note on `published_at` for a concrete case:
   add the new column, backfill it in Python, swap over — don't edit a
   column other code already reads).
4. `alembic upgrade head` locally to confirm it runs clean, then commit.

## Bringing an existing (pre-Alembic) database under management

Any database that was created by `Base.metadata.create_all()` before this
migration chain existed already has the tables the baseline revision
(`23a82652c26c`) would create. Don't run `upgrade head` against it — that
tries to `CREATE TABLE` things that already exist and fails. Instead, tell
Alembic it's already there:

```bash
alembic stamp head
```

From that point on, `alembic upgrade head` applies only what's new.
