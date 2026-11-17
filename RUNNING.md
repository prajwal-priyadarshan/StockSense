# Running StockSense locally

A step-by-step guide to start the project on your machine, check that it works, and stop it.

Run every command from the project root:

```bash
cd /Users/gprajwalpriyadarshan/Desktop/Projects/Tier1/StockSense-AI   # repository root; make targets run backend commands from backend/
```

---

## 1. Prerequisites

| Tool | Why | Check |
|---|---|---|
| Python 3.11+ | Runs the services | `python3 --version` |
| [uv](https://docs.astral.sh/uv/) | Installs packages and runs the services | `uv --version` |
| Docker Desktop (with Compose) | Runs Postgres, Redis, Kafka, Temporal and other infrastructure | `docker compose version` |
| Node.js | Only if you want to serve the optional dashboard | `node --version` |

Docker Desktop must be open and running before you continue.

---

## 2. First-time setup

### 2.1 Configure environment variables

`.env` already exists in this project. Open it and check the values:

```bash
open -e .env
```

- Fill in broker credentials (Kite / Angel One) if you have them.
- Never commit `.env` to git. It is already in `.gitignore`.
- If you ever need to start from scratch, copy the template: `cp .env.example .env`.

### 2.1b Runtime database logins (row-level security)

Tenant isolation only works when services connect as a role that is **not a superuser**, because
a superuser bypasses row-level security. After `make migrate`, create the two runtime logins once:

```bash
STOCKSENSE_API_PASSWORD='<12+ chars>' STOCKSENSE_WORKER_PASSWORD='<12+ chars>' \
POSTGRES_DSN="postgresql://stocksense:<admin password>@localhost:5432/stocksense" \
  backend/scripts/create_login_roles        # or: make login-roles
```

Then set `POSTGRES_RUNTIME_USER` and `POSTGRES_RUNTIME_PASSWORD` in `.env`: `stocksense_api` for the
gateway and push, `stocksense_worker` for everything else. `POSTGRES_USER` stays the admin login,
used only for migrations. In `paper` and `live` the services refuse to start without them. In
`local` they are optional, and without them the services run as the admin login (RLS bypassed).

### 2.2 Install the Python workspace

```bash
make setup
```

This runs `uv sync --all-packages` and installs every package in the project.

### 2.3 (Optional) Set up the pre-commit hooks

Only needed if you plan to commit code:

```bash
(cd backend && uv run pre-commit install)
```

---

## 3. Start everything

```bash
make run
```

This does four things in order:

1. Starts the Docker infrastructure (Postgres, Redis, Redpanda/Kafka, Temporal, SeaweedFS, and others).
2. Applies the database migrations.
3. Creates the Kafka topics.
4. Starts the application services in the background.

The first run takes a few minutes because Docker has to download images.

---

## 4. Check that it is running

```bash
make status
```

Each service should show `ready`:

| Service | Port | What it does |
|---|---|---|
| `tick_ingest` | 8002 | Receives live market ticks from the broker |
| `stream_engine` | 8001 | Turns ticks into bars and features |
| `push` | 8003 | WebSocket server that streams live data to the browser |
| `gateway` | 8004 | REST API (`http://localhost:8004`, health at `/healthz`) |

Other useful addresses:

| Address | What it is |
|---|---|
| http://localhost:8004/healthz | API health check (should return `{"status":"ok"}`) |
| http://localhost:8080 | Redpanda Console (view Kafka topics and messages) |
| `ws://localhost:8003/ws` | Live data WebSocket |

Service logs are written to `logs/services/<name>.log`, for example:

```bash
tail -f logs/services/gateway.log
```

---

## 5. Open the dashboard (optional)

The dashboard is a plain HTML page. Nothing serves it automatically, so start a small web server in a **separate terminal**:

```bash
cd tools/dev-dashboard
python3 -m http.server 5500
```

Then open:

- http://localhost:5500/ for the main dashboard
- http://localhost:5500/ops.html for the operations page

The API routes under `/v1` require login, so the page may ask you to sign in.

---

## 6. Stop everything

```bash
make stop    # stops the application services
make down    # stops the Docker infrastructure containers
```

Your data is kept when you stop. To delete all local data and start fresh, run `make reset`. This removes the Docker volumes, so use it with care.

---

## 7. Daily commands

| Command | What it does |
|---|---|
| `make run` | Start everything |
| `make status` | Check which services are ready |
| `make stop` | Stop the services |
| `make down` | Stop the infrastructure |
| `make lint` | Check code style (Ruff) |
| `make typecheck` | Check types (mypy) |
| `make test` | Run the full test suite (pytest) |
| `make migrate` | Apply database migrations only |
| `make login-roles` | Create or rotate the runtime database logins (needs the two password variables) |
| `make topics` | Create Kafka topics only |

---

## 8. Troubleshooting

**"port X is in use by another process"**
Something is already using that port. The gateway (8004) and push server (8003) may still be running from an earlier session. Run `make stop` first, then `make run` again. To see what is using a port:

```bash
lsof -nP -iTCP:8004 -sTCP:LISTEN
```

**A service shows `down` after `make run`**
Read its log to find the error:

```bash
cat logs/services/<service_name>.log
```

**`tick_ingest` keeps failing**
This service connects to the broker. Without valid credentials in `.env` it will fail. The rest of the app can still run without it.

**Docker containers will not start**
Make sure Docker Desktop is open. Then check what is running:

```bash
docker ps
```

**Database or Kafka looks broken or out of date**
Run `make reset` to recreate the infrastructure, then `make run` again. This deletes local data.

**Dependency errors after pulling new code**
Run `make setup` again to refresh the Python packages.

---

## Quick reference

```bash
make setup     # first time only
make run       # start
make status    # check
make stop      # stop services
make down      # stop infrastructure
```
