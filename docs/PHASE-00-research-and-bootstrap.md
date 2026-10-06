# Phase 00 — Research, Decisions and Repository Bootstrap

| Field | Value |
|---|---|
| Depends on | Nothing |
| Unlocks | Phase 01 |
| Release | R0 — Plumbing |
| Demo at end | Verified constraints document, accepted ADRs, a monorepo that installs, lints, type-checks and runs an empty test suite in CI |

---

## 1. Goal

Remove the biggest unknowns **before** writing system code, and create the repository skeleton
every later phase builds on.

## 2. Why this phase exists

StockSense depends on external systems you don't control: the broker API, exchange data, news
sources, regulations, and a dozen open-source tools. If one of them doesn't behave the way the
architecture assumes (for example, a feed connection limit, a licence restriction, or a data
source that blocks automated access), you want to know now — not after building three phases on
top of it.

## 3. Prerequisites

- [ ] Read `README.md`, `PRD.md`, `ARCHITECTURE.md`, `TRD.md` end to end.
- [ ] Zerodha account (existing) and access to the Kite Connect developer console.
- [ ] GitHub repository created (private).
- [ ] Local machine with Docker, Git, Python 3.11+.

## 4. Scope

**In scope**
- Verification register items V1, V5, V10 fully; V2–V4, V14 at least researched.
- ADRs 0001–0010 (TRD §17) drafted; 0001, 0002, 0003, 0005, 0007, 0009 accepted.
- Monorepo skeleton, tooling, CI, pre-commit, docs folder.
- A written decision on v1 universe tier and horizons.

**Out of scope**
- Any service code, database schema, or event implementation.

## 5. Architecture slice

None of the runtime architecture is built. This phase produces the constraints and conventions
the architecture operates under.

## 6. Step-by-step instructions

### 6.1 Verify external constraints
1. **Broker (V1–V4).** From Kite Connect's official documentation, record:
   - What the subscription costs and includes (REST, historical data, WebSocket streaming).
   - WebSocket instrument limits per connection and connections per API key.
   - Subscription modes and which fields each mode provides.
   - Access token lifetime and re-login flow.
   - Historical data granularity and lookback limits for minute bars.
   - Order API rate limits.
   Write findings in `docs/research/broker.md` with links and dates checked.
2. **Exchange data (V5, V14).** Check NSE/BSE terms of use for automated access, trading session
   timings (pre-open, normal, closing), and a reliable holiday calendar source. Write
   `docs/research/exchange-data.md`.
3. **Unofficial libraries (V6).** Install nselib and jugaad-data in a scratch environment; test
   which endpoints work today (bulk/block deals, FII/DII, F&O ban list, index constituents). Note
   failures. Write `docs/research/nse-libraries.md`.
4. **News sources (V7).** Shortlist 2–3 news/filings sources with acceptable terms and a way to
   access them programmatically. Write `docs/research/news-sources.md`.
5. **Regulation (V8, initial pass).** Read the current SEBI retail algo framework and Zerodha's
   notices. Record what applies to a personal-use system. Write `docs/research/regulation.md`.
   This is revisited in Phase 07/08.
6. **Tool licences and versions (V10).** For each tool in TRD §2, record current stable version,
   licence, maintenance activity. Write `docs/research/tooling.md`.

### 6.2 Make decisions (ADRs)
Create `docs/adr/` and write ADRs using the TRD §17 template:
1. **0001 Monorepo and packaging** — uv workspaces vs Poetry; directory layout (ARCHITECTURE §14).
2. **0002 Pinned stack versions** — from `tooling.md`.
3. **0003 Kafka client library** — confluent-kafka vs aiokafka (consider async support,
   performance, maintenance).
4. **0004 Stream processing approach** — async consumers first, migration criteria to a stream
   framework (e.g. sustained lag, throughput per partition).
5. **0005 Agent framework** — PydanticAI vs plain tool-calling inside Temporal activities.
6. **0006 LLM gateway** — LiteLLM vs custom thin gateway; providers and model classes.
7. **0007 Horizons and scenarios** — confirm intraday/1d/5d/20d and `rerate/range/derate`
   thresholds (k·σ).
8. **0008 Correlation discount form** — `1/n` vs `1/√n` (can be revisited after Phase 04 data).
9. **0009 Universe tier for v1** — T1 watchlist, T2 Nifty 50, or T3 Nifty 500, based on V2.
10. **0010 Data sources** — which news, filings and flow sources are in v1.

### 6.3 Bootstrap the repository
1. Create the directory tree in §7 (empty packages with `__init__.py` and `pyproject` entries).
2. Configure tooling:
   - Formatter + linter (e.g. ruff), type checker (mypy or pyright, strict mode).
   - pytest with coverage; hypothesis installed.
   - pre-commit hooks: format, lint, type-check changed files, secret scanning.
3. CI (GitHub Actions): install workspace → lint → type-check → tests → (later) schema checks.
4. Add `.env.example`, `.gitignore`, `CODEOWNERS` (optional), `CONTRIBUTING.md` (your own rules).
5. Copy this documentation set into `docs/`.
6. Add `Makefile` or `justfile` targets: `setup`, `lint`, `typecheck`, `test`, `up`, `down`.

### 6.4 Write the project conventions
In `docs/conventions.md` define: naming (services, topics, tables), time handling (UTC storage,
IST display), ID format (UUIDv7), logging fields, error handling, commit message format, branch
strategy.

## 7. File structure after this phase

```
stocksense/
├── README.md
├── CONTRIBUTING.md
├── Makefile                      # or justfile
├── pyproject.toml                # workspace root
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── README.md                 # this guide's index
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── TRD.md
│   ├── conventions.md
│   ├── phases/                   # PHASE-00 … PHASE-08
│   ├── research/
│   │   ├── broker.md
│   │   ├── exchange-data.md
│   │   ├── nse-libraries.md
│   │   ├── news-sources.md
│   │   ├── regulation.md
│   │   └── tooling.md
│   └── adr/
│       ├── 0001-monorepo-and-packaging.md
│       ├── 0002-pinned-stack-versions.md
│       ├── 0003-kafka-client-library.md
│       ├── 0004-stream-processing-approach.md
│       ├── 0005-agent-framework.md
│       ├── 0006-llm-gateway.md
│       ├── 0007-horizons-and-scenarios.md
│       ├── 0008-correlation-discount.md
│       ├── 0009-universe-tier.md
│       └── 0010-data-sources.md
├── packages/
│   ├── schemas/          (pyproject.toml, src/stocksense_schemas/__init__.py)
│   ├── domain/
│   ├── clock/
│   ├── events/
│   ├── data_access/
│   ├── llm_client/
│   ├── config/
│   └── observability/
├── services/             (empty; created per phase)
├── workflows/
├── pipelines/
├── replay/
├── web/
├── infra/
│   ├── compose/
│   ├── migrations/
│   ├── grafana/
│   └── scripts/
└── tests/
    ├── unit/
    ├── integration/
    ├── replay/
    ├── property/
    ├── fault/
    └── load/
```

## 8. Deliverables

1. Six research documents with sources and dates checked.
2. Ten ADRs (six accepted, four may remain proposed).
3. Bootstrapped monorepo passing CI.
4. `docs/conventions.md`.
5. Updated Verification Register in `TRD.md` §18 with findings.

## 9. Acceptance criteria

- [x] Every item V1, V5, V10 has a documented answer with a source link.
- [x] V2, V3, V4, V14 researched; open questions listed if not fully answered.
- [x] ADR 0009 states the v1 universe tier and why (based on broker limits and cost).
- [x] ADR 0007 states horizons, scenario definitions and thresholds.
- [x] `make setup && make lint && make typecheck && make test` succeed on a clean clone.
- [ ] CI is green on the main branch (not independently verified — no `gh` CLI/API auth available
      in this pass; the same checks pass locally, so CI should be green once pushed, but this
      wasn't confirmed against the actual GitHub Actions run).
- [ ] No secrets anywhere in the repository history — **fails**: a real `GROQ_API_KEY` and
      `NEWS_API_KEY` are committed in the retired `archive/legacy-app` history (commit `badb41f`,
      already on `origin/main`). Owner has chosen to rotate the keys at the provider rather than
      rewrite git history; history was deliberately left untouched. Both keys should be treated as
      compromised regardless of the repo being private.

## 10. Tests

- A trivial test per package proving imports and packaging work.
- CI job proving the workspace installs from scratch.

## 11. Metrics to record

None (no runtime yet). Record in the outcome log: chosen tier, horizons, and any constraint that
forces an architecture change.

## 12. Risks and pitfalls

| Risk | Mitigation |
|---|---|
| Spending weeks on research | Time-box each research item; mark unknowns and move on |
| Broker limits smaller than expected | Choose T1/T2 tier; design keeps T3 possible later |
| Unofficial NSE libraries fail | Plan multiple sources; adapters degrade gracefully |
| Over-engineering tooling | Only the tooling listed here; add more when a phase needs it |

## 13. Items to verify in this phase

V1, V2, V3, V4, V5, V6 (initial), V7 (initial), V8 (initial), V10, V14.

## 14. Outcome log (fill in when done)

| Item | Result |
|---|---|
| Universe tier chosen | T2 — Nifty 50 (ADR-0009). Broker instrument limits do not constrain this choice (Nifty 50 uses ~1.7% of a single WebSocket connection's 3,000-instrument budget, Nifty 500 only ~17%); the deciding factors are TimescaleDB write volume and LLM evidence-extraction cost, kept bounded at T2 while the pipeline is unproven. |
| Horizons confirmed | Intraday nowcast, 1d, 5d, 20d; scenarios `rerate`/`range`/`derate` on `±k·σ_h`, `k=1.0` uniform starting threshold, to be tuned per horizon/regime after Phase 03 calibration data (ADR-0007). |
| Kite limits found | ₹500/month per API key (REST + historical + WebSocket, no separate tiers). WebSocket: 3,000 instruments/connection, 3 connections/key. Access tokens expire daily ~06:45–07:30 IST, manual re-login required (no refresh token). Historical minute-bar lookback capped at 60 days/request (longer for coarser intervals; 2000 days for daily). Orders: 10 req/s, 400/min, 5,000/day, max 25 modifications/order. Full detail in `docs/research/broker.md`. |
| Architecture changes required | None forced. Two new infra requirements surfaced (not architecture changes): (1) Phase 08's broker adapter needs a stable/static egress IP for SEBI's algo-trading static-IP-whitelisting rule (`docs/research/regulation.md`); (2) `nselib`'s `cash_market` submodule is broken on import in the current release — use `nselib.nsdl_fpi` for FPI flow instead, and pin `xlrd>=2.0.1` alongside `nselib` (`docs/research/nse-libraries.md`). Both are adapter-level/config-level items, absorbed by the existing "unofficial sources degrade gracefully" design principle. |
| Date completed | 2026-09-23 |

## 15. Handoff to Phase 01

Phase 01 needs: accepted ADRs 0001–0003, pinned versions (0002), the repo skeleton, CI, and
conventions (IDs, time handling, naming).
