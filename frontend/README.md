# StockSense web app

The real product frontend (React + TypeScript + Vite), built against `docs/UI-SPEC.md`. This is
separate from `tools/dev-dashboard`, which stays as a plain-JS feed-debugging tool and is not
touched by this app.

## Running it

The app talks directly to the gateway's REST API - no build-time proxy. Make sure the gateway
(and its dependencies: Postgres, Redis, the tick ingestor) are running first:

```sh
# from the repo root
make up       # infra containers
make run      # tick_ingest, stream_engine, push, gateway
make status   # confirm gateway is "ready" on port 8004
```

Then, from this directory:

```sh
npm install
npm run dev
```

Vite serves on `http://localhost:5173` by default. The gateway's CORS policy already allows any
`localhost`/`127.0.0.1` origin (see `create_app` in
`services/gateway/src/stocksense_gateway/main.py`), so no proxy is needed.

By default the app points at `http://localhost:8004`, the gateway's own default bind port. To
point at a different gateway, copy `.env.example` to `.env` and set `VITE_GATEWAY_URL`.

Log in with the password from `GATEWAY_LOGIN_PASSWORD` in the repo root's `.env` - the gateway is
single-user and password-only (`routers/auth.py`), matching `tools/dev-dashboard/app.js`'s login.

## Other scripts

```sh
npm run build    # tsc -b && vite build
npm run test     # vitest run
npm run lint     # oxlint
npm run preview  # preview a production build
```

## What's built, and what's a documented gap

See the header comments in `src/pages/DashboardPage.tsx`, `src/pages/StockPage.tsx`,
`src/pages/CalibrationPage.tsx`, `src/pages/AlertsPage.tsx`, `src/pages/ChatPage.tsx`,
`src/pages/TradingPage.tsx` and `src/pages/SettingsPage.tsx` - each page documents, against the
actual gateway router it calls, which parts of `docs/UI-SPEC.md` it fully implements and which
parts it cannot yet (because the backend doesn't return that field or expose that endpoint),
rather than inventing data to fill the gap. `src/types/api.ts`'s header explains the same policy
for the type layer.
