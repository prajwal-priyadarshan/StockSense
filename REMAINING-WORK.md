# StockSense: Remaining Work (Docs vs Code Gap Register)

| Field | Value |
|---|---|
| Purpose | One place listing every feature, component, test, document and decision that the docs specify and the code does not yet deliver |
| Compiled | 2026-11-16, on branch `refactor/frontend-backend-split` |
| Last audited | 2026-11-24, on branch `fix/no-edge-when-evidence-ignored` at `394ddb6`: every item in sections 3 to 19 re-checked against the code and tests (see 0.1) |
| Audience | The owner, who intends to complete the project exactly as planned |
| Companion docs | `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/TRD.md`, `docs/MULTI-TENANCY.md`, `docs/UI-SPEC.md`, `docs/FOLDER-STRUCTURE.md`, `docs/PHASE-00` to `docs/PHASE-08` |

---

## 0. How to read this file, and how reliable it is

### 0.1 Method (what was and was not checked)

| Source | Depth of reading |
|---|---|
| `docs/PRD.md`, `TRD.md`, `ARCHITECTURE.md`, `MULTI-TENANCY.md`, `UI-SPEC.md`, `FOLDER-STRUCTURE.md` | Read in full or in all the sections that specify features, tables, endpoints, rules and tests |
| `docs/PHASE-01` to `PHASE-08` | Scope, step-by-step instructions, deliverables, acceptance criteria and every dated status update were read. The "risks", "metrics" and "tests" prose was skimmed |
| `docs/compliance.md`, `docs/runbooks/*` | Read in full |
| `docs/adr/*`, `docs/research/*` | Statuses and the verification register were read; the bodies of the research notes were not re-read |
| Code | Full file inventory (every tracked file with line counts); every migration name; every gateway route; every workflow; every module docstring in `agents`, `belief`, `trading`, `alerts`; the Skeptic and Risk Warden function lists; frontend routes and page headings; compose services; CI; settings; topics; metrics. **Not every line of the roughly 25,700 non-test lines was read.** Function bodies, edge cases and test contents were not audited line by line |

**Re-audit of 2026-11-24 (sections 3 to 19).** Each open or done item was re-read against the repository at `394ddb6`: files, migrations, routes, metrics and topics were looked up, and the cited tests were run. Backend: `uv run pytest` passed 1101 tests with none skipped (Postgres, Redis, Temporal and the object store were up, so the integration tests ran, not skipped). Frontend: `npx vitest run` passed 61 tests in 10 files. Commit hashes were added to every done item from `git log`; where a status said "done 2026-11-16" but the code landed in `dca6ca0` on 2026-11-17, the commit date is used. Items finished before 2026-11-16 carry no hash when only the 2026-11-04 restructure commit (`b051c5c`) shows in the history. Figures measured in the owner's live sessions (latency, minute-bar comparison, the Groq eval numbers) cannot be reproduced from the repository and were not re-measured; for those the code path and the committed report were checked, not the number.

Consequence: anything listed under "Not built" below was confirmed absent by file inventory and search. Anything described as
"Built" means a file and its docstring exist and the phase docs claim it works; it does **not** mean it is correct or complete.
Items marked **(verify)** are places where the evidence was ambiguous and the code should be opened before relying on the line.

### 0.2 Status vocabulary

Checklist marks: `[x]` done and verified, `[~]` drafted or partly done and awaiting a decision or follow-up, `[ ]` open.

| Tag | Meaning |
|---|---|
| NOT BUILT | Specified in the docs; no corresponding code, table, file or service was found |
| PARTIAL | Some of it exists; the gap is stated |
| BUILT, UNVERIFIED | Code and tests exist, but the docs say it has not run against the real external system (live broker, live model, live market) |
| BLOCKED (external) | Cannot be completed by writing code: needs a lawyer, a broker, a market session, a model key, or calendar time |
| DECISION | An ADR or a product choice is needed before implementation |

### 0.3 Budget rule applied throughout

The project memory records that the owner cannot pay recurring subscriptions (for example the Rs 500 per month Kite Connect plan).
Every item that implies a paid service lists a free path first. Paid options are named only as swappable adapters.

---

## 1. Where the project actually stands

### 1.1 The README is out of date

The README was brought up to date on 2026-11-16 (P-01) but has drifted again: it still says 20 migrations and 778 tests (see P-01).
The repository contains considerably more than the older README claimed:

- 32 migrations (`0001` to `0032`). `0001` to `0020` cover forecasts, beliefs, evidence, LR tables, reliability, tempering, alerts,
  conversations, documents with pgvector, and the whole `trading` schema; `0021` to `0032` add the `platform` and `tenant` schemas,
  `tenant_id` and forced row-level security on every class T table, runtime grants, users moved to `platform`, belief-engine
  state and projections, soft-deleted alert rules, per-tenant trading policies, the active-watchlist function, retention and
  compression, and alert-rule scope.
- `packages/belief`, `packages/agents`, `packages/alerts`, `packages/trading`, `packages/documents`, `packages/llm_client`,
  `packages/tenancy`, `packages/security`, `packages/quotas`, `packages/tools`, `services/auditor`, `services/scouts/news`,
  `services/tenant`, `services/belief_engine`, `services/ranking`, `services/sentinel`, `services/technical_analyst`,
  `workflows` (DeepAnalysis, Eod, TradeProposal).
- A real React frontend in `frontend/` (dashboard, stock, chat, alerts, calibration, trading, settings pages) plus the legacy
  `tools/dev-dashboard`.
- Replay reports dated 2026-10-05 to 2026-11-18 showing the EOD cycle, calibration, trading replay and live sessions were run.

Item P-01 tracks bringing the README and phase docs back in line.

### 1.2 The shape of what exists

The implementation that exists is an **end-of-day batch system with an event-driven belief path beside it**, running for one owner
workspace on top of a tenancy and security foundation, and fed by a **real-time ingestion path that has delivered live ticks since
2026-11-17** (X-01):

1. Price data enters through REST backfill (Nifty 50 daily and one-minute bars) and the Angel One WebSocket tick feed, which
   `ResilientFeed` re-logs in and resubscribes when it drops.
2. A daily Temporal schedule (`eod-daily`, 16:00 IST) runs a bar refresh, then the EOD job (`services/auditor`): features, forecasts,
   beliefs, alerts and proposals. In parallel, `services/belief_engine`, `services/ranking`, `services/sentinel` and
   `services/technical_analyst` consume the Redpanda topics and publish beliefs, ranked screener lists, alerts and intraday evidence.
3. The gateway serves the stored results to authenticated workspaces (real accounts, per-request tenant context, quotas); chat and deep
   analysis are grounded in stored results.
4. Trading exists as a paper-only path (`SimBroker`); the live broker adapter exists but is not connected to anything.

What the docs describe is a **continuous, event-driven, multi-tenant** system. The tenancy layer is built (Area A); the event-driven
layer is partly built. The topics list (`backend/topics.yaml`) now has sample, config, market (ticks, bars, signals, gap), forecast,
drift, view, `evidence.created`, `challenge.raised`, `reliability.updated`, `belief.updated`, `screener.updated` and
`alert.triggered`. Still missing: `model.output`, `calibration.report`, `news.raw`, `filings.raw`, `flows.raw`, `corp.actions`,
`alert_rule.changed`, `analysis.requested`, `order.*`, `proposal.*`, `approval.*`, `watchlist.changed`, `killswitch.toggled`,
`portfolio.synced`, `tenant.*`, `member.changed`, `broker.*`, `support_session.*` and `quota.exceeded` (L-01).

### 1.3 Summary by phase

| Phase | Doc claim | Actual state (this audit) | Largest gaps |
|:-:|---|---|---|
| 00 | Done | Done, except V15 to V18 and V20 have no named owners | Verification owners (P-06) |
| 01 Part A | Code-complete | Built | Live-infra benchmarks never run (C-10) |
| 01 Part B | Not started | **Built for one deployment** (migrations 0021 to 0032, `packages/tenancy`, `security`, `quotas`, `services/tenant`, gateway accounts API, hash-chained audit log, 2 runtime DB roles, CI `isolation` job; 1101 backend tests pass). Not built: usage service, scheduled purge and chain verification, platform-staff login and `/admin/v1`, tenant-scoped prompts and LLM cache | A-20, A-35, A-42 to A-48, A-53, A-57 to A-61, A-63 to A-70, A-72, A-75, A-77 |
| 02 Part A | Code-complete, feed unverified | Built; live ticks have flowed since 2026-11-17; 2 of 5 sessions recorded | Replay of a recording, dynamic subscription, intraday models, online regime filter (C-05 to C-10, C-20 to C-22) |
| 02 Part B | Not started | Partly: the feed subscribes to the reference-counted union of every active workspace's watchlist plus the universe floor (tested); view subscriptions exist | Push-gateway tenant registry, caps and entitlement checks, view-subscription expiry and table, broker-disconnect propagation (C-11, C-16 to C-19) |
| 03 | Early | Mostly built offline; calibration report exists; retention and compression applied | Online regime filter, intraday nowcast, Dagster decision (ADR-0021 proposed), real MLflow registry, `quant_core` service |
| 04 | Not started per README | Built as a batch job and, since 2026-11-17, as an event-driven `belief_engine` with decay tick, rebuild command, ranking service and a technical analyst | Flow scout, regime-conditioned LRs and priors, missing evidence columns, belief quality (E-36, E-37), projections still partly missing |
| 05 | Not started per README | Guardrails built; Groq free tier configured and first live eval done; `packages/tools` built but not wired | LLM gateway as a service, filings scout, fundamental and regime analysts, prompt registry, tools wiring, filings and news in practice |
| 06 | Not started per README | Temporal EOD schedule, event-driven Sentinel with rule CRUD and scope, alert WS built | ChatTurn and Replay workflows, 4 of 7 deep-analysis stages, portfolio sync, notification-centre UI, email |
| 07 | Not started per README | Built for paper; per-tenant policies, platform kill switch, 14 Risk Warden rules | 20-session paper period, trading events and topics, `orders` channel, daily loss monitor |
| 08 | Not started | Guards, adapter, checklist, 12 runbooks exist; nothing live | Everything needing a live account, counsel, backups, ops, status page, admin |

---

## 2. Blockers that code cannot remove

These are listed first because they gate the ordering of everything else.

| ID | Blocker | Needed for | Free path / note |
|---|---|---|---|
| X-01 | **RESOLVED 2026-11-17 for the owner: live ticks flow end to end.** Root causes found and fixed: `.env` not found when services run from `backend/` (empty DB password), a Redis container created with a corrupt port binding, and no unique index on `market.bars_1s` (migration 0026). The cause of the 2026-10-06 failure is still unproven. Old text: **No live tick had ever been received.** Angel One WebSocket connects and the server closes it; the 2026-10-06 session failed with "max retry attempts reached", cause unknown | Phase 02 acceptance, recorded sessions, intraday models, online regime filter, live screener, tick-to-push latency | Debug during a market session (09:15 to 15:30 IST, weekdays). Check token, feed token, subscription mode and instrument tokens first |
| X-02 | **Two recorded market sessions of the five needed** (2026-11-17 committed; 2026-11-18 on disk, not committed; see C-07). Phase 03 intraday work needs five | Intraday nowcast, adaptive conformal, replay of live sessions | Depends on X-01; run the recorder (`backend/scripts/record_session`) each session |
| X-03 | **RESOLVED 2026-11-17: Groq free tier configured (`openai/gpt-oss-120b`), first live calls and eval report done.** Old text: **No LLM key had ever been configured**, so no live model call has been made. No measured extraction quality, quote-validity rate, grounding rate, or cost | Phase 05 acceptance, chat quality, Event Analyst, LLM Skeptic review | `.env.example` already documents Groq's free tier via the OpenAI-compatible provider. Set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` |
| X-04 | **20-session paper-trading period** not run. The policy proposes nothing because the strongest re-rating probability is 0.14 against a 0.55 entry threshold | Phase 07 acceptance, Gate A | Calendar-gated. Do not lower the threshold to manufacture activity (the docs are explicit). Needs better beliefs first |
| X-05 | **V15** (SEBI registration for serving recommendations to third parties) | Gate B, any non-personal use | Needs a qualified Indian securities lawyer. Cannot be inferred. Fallback: research-only mode |
| X-06 | **V16** (data-protection obligations) | Gate B | Needs privacy counsel |
| X-07 | **V17** (data-source terms for third-party use: NSE-derived data, Angel One, news) | Gate B; also the filings and flow scouts | Written terms. Until then keep personal-use only |
| X-08 | **V18** (broker API terms for many users' accounts) | Gate B, Phase 08 | Needs the broker's written answer |
| X-09 | **V8** (SEBI retail algo framework: algo ID, static IP, order-rate thresholds) | Gate A | Initial pass only; must be re-verified against the primary circular text at go-live |
| X-10 | **V19** (production Postgres, Redis, object store with backups, PITR, and a completed restore drill) | Gate B | Free path: self-hosted Postgres with `pg_basebackup` plus WAL archiving to the local S3-compatible store; document RPO and RTO |
| X-11 | **V20** (LLM provider retention and training terms for third-party data) | Before any tenant data reaches a provider | Read the chosen provider's terms; record the answer in the register |
| X-12 | **Flow Scout sources unverified** (V6 closed for personal use only). `nselib` has a broken `cash_market`; `xlrd` must be pinned | Phase 04 flow evidence, Phase 07 F&O ban rule fed from real data | Bulk and block deals, ban list and constituents work per `research/nse-libraries.md` |
| X-13 | **Filings source**: no public source found whose terms clearly permit automated ingestion | Filings Scout, Event Analyst on filings | `research/news-sources.md` chose BSE announcements RSS and Economic Times RSS for personal use. V17 reopens both |
| X-14 | **News feed URL not configured** (`NEWS_SCOUT_FEED_URL` unset; Google News RSS deliberately excluded for terms reasons) | News Scout in practice | A company investor-relations RSS or a licensed free-tier news API |
| X-15 | **V9, V11, V13** never researched (Temporal SDK features, pgvector index types, adaptive conformal inference papers) | Phase 05 and 06 correctness, intraday calibration | Read the primary docs and record results in the register |
| X-16 | **V12** only partially verified (`arch`, `hmmlearn`, scoring library APIs; `hmmlearn` flagged low-velocity) | Phase 03 | Full API verification outstanding |
| X-17 | **Broker credentials**: Angel One TOTP login must be refreshed daily; Kite Connect costs money | Live data | Stay on Angel One (free). Keep Kite behind the adapter |

---

## 3. Area A: Multi-tenancy and security (Phase 01 Part B, mostly built; audited 2026-11-24)

Source: `docs/PHASE-01-foundation.md` §4 Part B and §6B, `docs/MULTI-TENANCY.md`, `docs/PRD.md` F0, §5, §7, §9, `docs/TRD.md` §5.18, §5.19, §14.

State on 2026-11-24 (this section was written when none of it existed): migrations `0021` to `0032` add the `platform` and `tenant`
schemas and `tenant_id` with forced row-level security on every class T table; `packages/tenancy`, `packages/security`,
`packages/quotas` and `services/tenant` exist; the gateway resolves a tenant per request from a verified token, with Argon2id logins,
refresh rotation, quotas, idempotency keys, security headers and a tenant-visible hash-chained audit trail; the application connects
as two non-owner, non-`BYPASSRLS` login roles. The tests are in `backend/tests/integration` (`test_tenancy_schema`,
`test_tenant_service`, `test_runtime_roles`, `test_audit_log`, `test_gateway_accounts`, `test_repositories_tenant`) and
`backend/tests/unit` (`test_security_boundaries`, `test_tenant_call_convention`); all pass against the local Postgres. What is left is
listed item by item below: the usage service and scheduled jobs, platform-staff login and `/admin/v1`, tenant-scoped LLM requests,
the larger isolation suite (HTTP probes, role matrix, fault and fairness tests), the seed, export and delete scripts, and the
owner's decisions on the proposed ADRs.

### A.1 Decisions and ADRs not written

- [~] A-01 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0013 Tenancy model (shared database and schema with row-level security; alternatives rejected; escape hatch).
- [~] A-02 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0014 Authentication and session design.
- [~] A-03 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0015 Per-tenant secret encryption and key management (self-hosted KMS approach; key custody and backup decision).
- [~] A-04 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0016 Quota model and enforcement points.
- [~] A-05 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0017 Frontend stack (the frontend exists; the ADR is unwritten).
- [~] A-06 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0018 Quantile model library choice (code uses a GBM; decision unrecorded). See D-section.
- [~] A-07 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0019 Deep-analysis cache sharing across tenants.
- [~] A-08 (ADR drafted 2026-11-16, `745238c`, status proposed, awaiting owner acceptance) ADR-0020 Production deployment target.
- [~] A-09 (`745238c`; implementation notes added to ADR-0005/0006/0008 on 2026-11-16; accept or supersede still open) ADR-0006 (LLM gateway) is still `proposed`; ADR-0008 (correlation discount) is still `proposed`. Accept or supersede.

### A.2 Schemas and migrations (built as `0021` to `0025`; the doc's `0013_tenancy_and_rls.sql` number was taken)

Note: migration number `0013` was already used by `0013_forecasts.sql`, so the tenancy migrations took `0021` onward. The
`view_subscriptions` migration (C-19) takes the next free number, now `0033`; `docs/PHASE-02-realtime-data.md` already says so.

- [x] A-10 (done 2026-11-17, `dca6ca0`: migration 0021, all eight tables) `platform` schema: `tenants`, `users`, `plans`, `audit_log` (with `prev_hash`, `hash`), `usage_llm`, `usage_metered`,
  `support_sessions`, `incidents`.
- [x] A-11 (done 2026-11-17, `dca6ca0`: migration 0021, five tenant tables with forced RLS) `tenant` schema: `members`, `sessions`, `broker_connections`, `data_keys`, `quota_overrides`.
- [x] A-12 (done 2026-11-17, `dca6ca0`: migration 0022 added tenant_id to all 16 class T tables, keys made per-tenant) Add `tenant_id uuid NOT NULL` to every class T table: `app.watchlists`, `app.alert_rules`, alerts/notifications,
  conversations and messages, analysis reports (per-request attribution), and every `trading.*` table.
- [x] A-13 (done 2026-11-17, `dca6ca0`: enabled, forced, USING and WITH CHECK, no missing_ok; tested) Row-level security **enabled and forced** on every class T table, with policies carrying both `USING` and `WITH CHECK`,
  reading `current_setting('app.tenant_id')` without `missing_ok` so an unset context raises.
- [x] A-14 (done 2026-11-17, `dca6ca0`: every table classified S, T or P; tested) A comment on every table stating its class (S, T, P or J).
- [x] A-15 (done 2026-11-17, `dca6ca0`: real users live in platform.users (registration, A-33); migration 0025 repointed the three tables that referenced the legacy `app.users`. That table stays, with no new rows, until a later migration drops it. The owner's workspace is still seeded and carried by settings (`owner_tenant_id`)) Replace the fixed sentinel user (`app.users` seed `0011_seed_default_user.sql`, `DEFAULT_USER_ID`) with real users.
- [x] A-16 (done 2026-11-17, `dca6ca0`: kept in `ledger`; the class comment, not the schema, is what the registry and lint use) Reconcile schema placement: the docs put conversations, messages, notifications and analysis runs in `app` (class T); the
  code put them in `ledger` (`ledger.conversations`, `ledger.messages`, `ledger.alerts`, `ledger.analysis_reports`). Move or
  re-class them so the registry test can find them.
- [x] A-17 (done 2026-11-17, `dca6ca0`: tests/integration/test_tenancy_schema.py; proven to fail when FORCE is removed) Migration lint check: a test that enumerates `app`, `tenant` and `trading` tables and fails if any lacks `tenant_id`,
  RLS, a forced policy or a class comment. Write it first, as the doc instructs.
- [x] A-18 (done 2026-11-17, `dca6ca0`: login roles `stocksense_api` and `stocksense_worker` via `scripts/create_login_roles`; settings require them in paper and live; tests connect as the real logins and check privileges for every table and view; the real end-of-day cycle, Sentinel, proposals and reconciliation ran as the worker login on a migrated copy of the real data) Database roles: `stocksense_app` (no ownership, no `BYPASSRLS`), `stocksense_shared`, `stocksense_migrate`,
  `stocksense_admin_ro`; the application connects as `stocksense_app`; a test asserts the connected role has neither `BYPASSRLS`
  nor ownership of any tenant table.
- [x] A-19 (done 2026-11-17, `dca6ca0`: every index and key on a class T table leads with tenant_id; tested) Index convention: every index on a class T table leads with `tenant_id`.
- [ ] A-20 (audited 2026-11-24: there is no connection pooler in compose, settings or code, so the app connects straight to Postgres and `with_tenant` sets the tenant with `SET LOCAL` inside its transaction (tested in test_tenancy_schema.py). The question only arises when a pooler is chosen; re-check then) Confirm Postgres RLS with the chosen pooler preserves `SET LOCAL` for the transaction (item to verify, Phase 01 §13).

### A.3 `packages/tenancy` (built)

- [x] A-21 (done 2026-11-17, `dca6ca0`: packages/tenancy) `TenantContext` frozen dataclass (`tenant_id`, `user_id`, `role`, `plan`, `quotas`).
- [x] A-22 (done 2026-11-17, `dca6ca0`: with_tenant, tested against real Postgres) `with_tenant(conn, ctx)` async context manager: open a transaction and `SET LOCAL app.tenant_id`.
- [x] A-23 (done 2026-11-17, `dca6ca0`: tenant_key plus test_security_boundaries forbids `t:` key literals elsewhere) `tenant_key(ctx, kind, *parts)` building `t:{tenant_id}:{kind}:...`; lint test forbids literals starting `t:` elsewhere.
- [x] A-24 (done 2026-11-17, `dca6ca0`: TENANT_TABLES, checked against the database by test_registry_matches_the_class_t_tables) `TENANT_TABLES` registry shared by the export job, the deletion job and the isolation tests.
- [x] A-25 (done 2026-11-17, `dca6ca0`: alerts, conversations, analysis reports, watchlist and trading repositories; writes take tenant_id from the context; tested for two tenants) Convert every class T repository method to take `ctx: TenantContext` first, no default, no `Optional`
  (`alerts_repo`, `conversations_repo`, `watchlist_repo`, `trading_repo`, and the class T parts of `documents_repo`). Writes must set
  `tenant_id` from the context, not the payload.
- [x] A-26 (done 2026-11-17, `dca6ca0`, `f16cd4d`: tests/unit/test_tenant_call_convention.py; one listed exception, market_snapshot, reads only shared market data) Reflection test asserting that signature convention.
- [~] A-27 (`dca6ca0`; jobs, activities and workflows take or carry a context; the Sentinel, reconciliation and proposal steps of EOD run for the owner workspace only; no reflection test yet) Batch jobs (EOD, Sentinel, trading job, paper report) must take a tenant context too; the reflection test covers call sites.

### A.4 `packages/security` (built)

- [x] A-28 (done 2026-11-17, `dca6ca0`: packages/security passwords.py, Argon2id 64 MiB x3 x4, rehash detection, tested) Argon2id password hashing with documented parameters.
- [x] A-29 (done 2026-11-17, `dca6ca0`, `2f782c7`: access tokens with sub, tid, role, scope, jti, exp and kid; signing-key rotation with overlap; opaque refresh tokens stored hashed, rotated on use with reuse detection ending every session, and revoked on logout (test_tenant_service.py)) Access JWTs with `sub`, `tid`, `role`, `scope`, `jti`, `exp`; opaque refresh tokens stored hashed, rotated on use, revocable
  per session; signing-key rotation with overlap and `kid` in the header.
- [x] A-30 (done 2026-11-17, `dca6ca0`: envelope encryption with tenant-bound context and reported unwraps; test_security_boundaries.py confines unwrap to `packages/security` and `services/tenant`; a purge destroys the data key (A-40). Who holds the platform key and how it is backed up is the open decision in ADR-0015 (A-03)) Envelope encryption: platform key wraps a per-tenant data key; credentials encrypted with the tenant key; only the `tenant`
  service may unwrap; every unwrap logged with a reason; destroying the key supports crypto-shredding.
- [x] A-31 (done 2026-11-17, `dca6ca0`: only packages/security imports or declares a crypto library; unwrap confined; enforced by tests/unit/test_security_boundaries.py) Rule: no other package imports a crypto library (add a lint test).
- [x] A-32 (done 2026-11-17, `dca6ca0`: Settings refuses dev default secrets and secrets under 32 characters outside local) Remove the dev-only default secrets (`gateway_jwt_secret`, `gateway_login_password`) and fail startup outside `local`.

### A.5 `services/tenant` (built; scheduled jobs and platform-staff access open)

- [x] A-33 (done 2026-11-17, `dca6ca0`: registration in one transaction, failure-injection tested in test_tenant_service.py) Registration creating user, tenant, owner membership, default settings, default watchlist and plan in one transaction
  (atomic; failure injection test).
- [x] A-34 (done 2026-11-17, `dca6ca0`: login, refresh rotation with reuse detection, logout, /me, /me/tenants, switch; now served over HTTP by the gateway and tested end to end in test_gateway_accounts.py) Login, refresh (rotation), logout (revocation), `/me`, `/me/tenants`, tenant creation, tenant-switch token exchange
  (membership verified; never a client header).
- [~] A-35 (`dca6ca0`; invite-by-email, role change, removal and the last-owner rule are built and exposed at /tenant/members; platform roles are not) Members: invite, role change, removal; roles `owner`, `trader`, `member`, `viewer`; platform roles `platform_admin`,
  `platform_support`.
- [~] A-36 (`dca6ca0`, `2f782c7`; connect, disconnect (ciphertext wiped), list and events existed in the service; HTTP endpoints added 2026-11-17 (GET/POST/DELETE /v1/tenant/broker-connections). The feed dropping a disconnected tenant's contribution waits on the tenant-aware feed (C-12 to C-18)) Broker connections: connect (ciphertext only, emits `broker.connected`) and disconnect (deletes ciphertext, emits
  `broker.disconnected`, drops the tenant's feed contribution within one minute, audited).
- [~] A-37 (2026-11-18, `93b1354`: service and owner endpoints done and tested: a platform-staff request is visible to the workspace and audited, nothing is readable until the owner approves, approval is time-boxed (default 60 minutes, at most 4 hours), the server refuses a token once the session is over or lapsed, the token's role is platform_support so it can never write, approve a proposal or place an order, and either side can end it; there is no platform-staff login or HTTP route yet, so staff cannot start a request over the API) Support sessions: requested by platform role, approved by owner, time-boxed (default 60 min), read-only, visible to the
  tenant, expiry enforced server-side, can never approve a proposal or place an order.
- [~] A-38 (2026-11-17, `2f782c7`: set_suspended existed; the gateway now refuses a suspended, pending-deletion or deleted workspace even with a valid access token (status cached 30 s); platform-admin HTTP routes for suspend are not built) Suspend and unsuspend: effects within one minute (API suspension error, WebSockets closed, subscriptions dropped,
  trading halted, scheduled work skipped, data preserved, tenant told why).
- [x] A-39 (done 2026-11-18, `2f782c7`, `8aafee0`: POST /v1/tenant/export returns the document, and with an object store configured also stores it under the workspace's own prefix and returns a 15 minute presigned link; audited; owners only) Export job walking `TENANT_TABLES` and the tenant's object-store prefix, writing a machine-readable archive and a
  short-lived download link; audited.
- [~] A-40 (done 2026-11-18, `2f782c7`, `8aafee0`: typed-name confirmation, suspend at once, 30 day retention, then a platform purge that empties the workspace's object prefix first (and stops before touching the database if it cannot), deletes every row, destroys the data key and rolls back if anything is left; there is no scheduled job that runs the purge) Deletion: `pending_deletion`, suspend, retention window (suggested 30 days, a decision), hard delete of rows and objects,
  destroy the data key, tombstone the tenant row, run a verification job asserting zero residuals.
- [~] A-41 (`dca6ca0`; events tenant.created, tenant.suspended, tenant.deleted, broker.connected, broker.disconnected exist; they go to a sink, and are not on topics yet) Events: `tenant.created`, `tenant.suspended`, `tenant.deleted`, `member.changed`, `broker.connected`,
  `broker.disconnected`, `support_session.*`.

### A.6 `packages/quotas` (built) and `services/usage` (not a service; a rollup script exists)

- [~] A-42 (done 2026-11-17, `dca6ca0`: packages/quotas, eight dimensions, plans free and pro; storage and trading limits not yet enforced anywhere) Quota dimensions with windows and plan limits: API requests per minute, WebSocket connections, symbols watched, chat turns
  per day, deep analyses per day, alert rules, alerts per hour, storage, trading.
- [x] A-43 (done 2026-11-17, `dca6ca0`: atomic Redis INCR with expiry, window in the key, tested against real Redis with 50 concurrent calls) Redis counters at `t:{tenant}:quota:{dim}:{window}`, atomic, window encoded in the key.
- [~] A-44 (done 2026-11-17, `e2ae259`: applied to chat turns, deep analyses (rate), and watched symbols and alert rules (count); 429 carries X-Quota-Reset; alerts per hour, storage and trading orders are not enforced yet) `@enforces_quota("dimension")` decorator raising a typed `QuotaExceeded` carrying limit, observed value and reset time.
- [~] A-45 (done 2026-11-17, `dca6ca0`: per-tenant API limit in the gateway, 429 with Retry-After; per-user limit not built) Token-bucket API rate limiter (per tenant and per user) in the gateway. Currently none exists.
- [~] A-46 (2026-11-18, `223b154`: every metered use also bumps a per-day Redis counter and backend/scripts/usage_rollup copies the totals into platform.usage_metered (safe to run repeatedly); no scheduled run, no LLM cost attribution table, no shared-compute ratio and no quota.exceeded event) `usage` service: consume usage events, write `platform.usage_*`, run the daily rollup, cost attribution, shared-compute
  ratio, `quota.exceeded` events.
- [x] A-47 (done 2026-11-18, `3a3a151`: counters restart at zero when the store is lost (fails safe) and the quota service now notices via a heartbeat key and logs quota_store_reset once per reset; an alert rule on that log line is not written) Redis-loss behaviour: counters reset to a safe default and the event is logged visibly.
- [~] A-48 (audited 2026-11-24: plans `free` and `pro` with per-dimension limits exist (platform.plans, `packages/quotas`, `dca6ca0`) and use is metered and rolled up (A-46); cost attribution and a plan-change flow are not built. Payment processing is out of scope) Plan definitions and the billing seam (plans, quotas, metering, attribution). Payment processing itself is explicitly out of
  scope.

### A.7 Audit log

- [x] A-49 (`dca6ca0`; built in an earlier session (services/tenant/audit.py): append-only, hash-chained per tenant, written in the action's transaction, tested including tampering and concurrent writers. Trade decisions and the kill switch are audited in their own transaction (before an approval, after a kill-switch toggle), not the same one as the trade) Append-only, hash-chained per tenant, written in the same transaction as the action; helper recording actor, actor type,
  tenant, action, target, before, after, request ID and IP.
- [~] A-50 (`dca6ca0`; verify_chain exists and is tested; a scheduled job that reports breaks is not built) Chain verification job reporting breaks.
- [~] A-51 (2026-11-17, `993c9b5`: authentication, tenant and member changes (earlier), plus trade approvals and rejections and kill-switch toggles. Still unaudited: broker connect, limit changes, quota overrides, suspensions, support sessions, exports, deletions (those features do not exist yet)) Audited without exception: authentication, tenant and member changes, broker connect and disconnect, trading enablement,
  limit changes, approvals, rejections, kill-switch toggles, quota overrides, suspensions, support sessions, exports, deletions.
  Today only `trading.killswitch_audit` exists.
- [x] A-52 (done 2026-11-17, `993c9b5`: GET /v1/tenant/audit, owners only, newest first, cursor paged, tested to show nothing from another workspace) Tenant-visible audit view (`GET /tenant/audit`).

### A.8 Cache, bus and object-store isolation

- [~] A-53 (audited 2026-11-24: quota and usage counters use `t:{tenant}:...` through `tenant_key` and a lint test forbids other `t:` literals (A-23); the `alerts` pub/sub channel is still one shared channel with the tenant in the message, which the push relay's per-tenant filtering was not audited for; the kill switch is a per-tenant database row, not a Redis key) All class T Redis keys under `t:{tenant_id}:*` via the helper (today `live:*`, `belief:*` are shared and fine; class T keys
  such as alerts channel and kill switch are not tenant-keyed).
- [x] A-54 (done 2026-11-17, `f2da39d`: see L-02; envelope-level tenant_id stays in the payload, not the envelope) Every class T event carries `tenant_id`; consumers reject it when absent (envelope support and tests).
- [~] A-55 (2026-11-18, `8aafee0`: tenants/{id}/ keys are built only by tenancy/objects.py and exports and the purge use them; recorded LLM calls still go to a local file, not the tenant prefix, and shared/ keys are not wrapped in a helper) Object-store prefixes `shared/...` and `tenants/{tenant_id}/...`; LLM call recordings stored under the tenant prefix.
- [x] A-56 (done 2026-11-17, `dca6ca0`: lint forbids a tenant label on any metric) `tenant_id` never used as a Prometheus label (lint test).
- [ ] A-57 `tenant_context_missing_total` metric, alerting if above zero.

### A.9 LLM isolation (ties to Area F)

- [ ] A-58 Gateway refuses a request carrying data from more than one tenant.
- [ ] A-59 A tenant-input task never reuses a cache entry created for another tenant; shared-input tasks may share.
- [ ] A-60 Prompt builder takes `TenantContext` and refuses two tenant IDs.
- [ ] A-61 `needs_portfolio` flag and redaction (redaction exists in `llm_client/redact.py`; confirm the flag semantics match the spec).

### A.10 Isolation test suite (blocking CI job)

The doc's `tests/isolation/` (11 tests) and `tests/security/` directories do not exist; the equivalent tests live in `tests/integration` and `tests/unit` (see the tests named above) and the CI job `isolation` runs them and fails if any skip.

- [~] A-62 (table classes, RLS policies and index convention tested; the file is test_tenancy_schema.py, not the doc's names) `test_table_registry`, `test_rls_policies`, `test_index_convention`
- [~] A-63 (two-tenant isolation proven per repository and for unset context on every class T table; not parametrised over TENANT_TABLES, and no HTTP cross-tenant probe yet) `test_two_tenant_crud` (parametrised over `TENANT_TABLES`), `test_context_unset`, `test_cross_tenant_probe` (404 everywhere)
- [~] A-64 (audited 2026-11-24: a lint test forbids building `t:` cache keys outside the tenancy package and tenant-scoped events are tested to carry a tenant (L-02, `f2da39d`); the prompt-isolation and LLM-cache tests wait on A-58 to A-60) `test_cache_keys`, `test_event_envelope`, `test_prompt_isolation`, LLM cache test
- [x] A-65 (done 2026-11-18, `2f782c7`, `8aafee0`: tests in test_tenant_service.py cover the export contents (no credentials, no other workspace), deletion (typed name, retention window, nothing left behind) and the object-store prefix being emptied; a separate verification job is not written) `test_deletion_complete`, `test_export_complete`
- [ ] A-66 Quota fairness load test (NFR-15: a saturated tenant must not raise another's p95 by more than 20 percent)
- [~] A-67 (audited 2026-11-24: login failure parity, refresh rotation with reuse detection, expiry by an injected clock, membership checks on switch and the last-owner rule are tested (test_tenant_service.py, test_gateway_accounts.py); there is no matrix over every role and endpoint and no IDOR probes) Authentication and authorisation matrix over every role and endpoint; token expiry, revocation, refresh rotation, replay; IDOR probes
- [~] A-68 (audited 2026-11-24: a failure injected halfway through registration leaves nothing behind, and a purge that cannot empty the object store stops before touching the database (test_tenant_service.py); no test kills a process mid-registration or mid-deletion) Fault tests: kill the process mid-registration and mid-deletion
- [~] A-69 (audited 2026-11-24: the CI job `isolation` in ci.yml (`dca6ca0`) runs the tenancy tests against TimescaleDB and fails if any skip; `.github/workflows/migrations.yml` exists since `1de9c37` but has never run on GitHub; there is no separate isolation.yml) CI workflows `isolation.yml` (required check) and `migrations.yml` (lint)
- [ ] A-70 (audited 2026-11-24: none of the four scripts exists in backend/scripts) `backend/scripts/seed_demo_tenant`, `verify_isolation`, `export_tenant`, `delete_tenant`

### A.11 Gateway changes that depend on tenancy

- [x] A-71 (done 2026-11-17, `dca6ca0`: the gateway resolves a TenantContext per request from the verified token and rejects requests without one) Every request resolves a tenant from the verified token; a request with no tenant context is rejected, never defaulted.
- [~] A-72 (audited 2026-11-24: row-level security and the workflow-id prefix check make another workspace's id return 404 on alert rules, alerts, proposals, orders, chat sessions and analysis runs; no HTTP cross-tenant probe test proves it endpoint by endpoint) Cross-tenant object access returns 404 (not 403) for every ID-taking endpoint.
- [x] A-73 (done 2026-11-17, `dca6ca0`: owner, trader, member, viewer enforced on approve, kill switch, watchlist, chat, analysis and rules; approver recorded as the user id) Role enforcement per endpoint (`owner`, `trader`, `member`, `viewer`).
- [x] A-74 (done 2026-11-17, `dca6ca0`: required on every authenticated effectful request, replay and reuse refusal, scoped to the caller; the web client sends it) `Idempotency-Key` required on every effectful POST.
- [~] A-75 (done 2026-11-17, `dca6ca0`: RFC 7807 for every error; ETag and cursor pagination still open) RFC 7807 problem responses; `ETag` on snapshot endpoints; cursor pagination.
- [x] A-76 (done 2026-11-17, `dca6ca0`: security headers, 1 MiB body cap, no exception text in 500s; CORS is still the local-dev regex) Security headers, body-size limits, strict CORS, no stack traces in responses (only CORS exists today).
- [ ] A-77 Separate `/admin/v1` prefix and network path for platform roles.

---

## 4. Area B: Platform, infrastructure, CI and repository hygiene

Sources: `docs/FOLDER-STRUCTURE.md`, `docs/TRD.md` §4, `docs/ARCHITECTURE.md` §11.

### B.1 Compose and deployment

- [ ] B-01 `docker-compose.services.yml`: only the infrastructure compose exists; application services run via
  `backend/scripts/run_services`. Dockerfiles exist for push, gateway, stream_engine, tick_ingest, price scout and sample only.
- [ ] B-02 Dockerfiles for: auditor, news scout, workflows worker, and every future service.
- [ ] B-03 `docker-compose.workflows.yml` (Temporal workers; today Temporal is only a profile in the infra file).
- [ ] B-04 `docker-compose.live.yml` (live-trading profile with guards).
- [ ] B-05 `docker-compose.observability.yml` as a separate file (today it is a profile).
- [~] B-06 (2026-11-17, `c69f691`: the six images pulled on this machine are pinned by digest; temporalio/ui, otel-collector, prometheus and grafana are still latest because they were not pulled and a digest cannot be verified without downloading) Container images pinned (README says images use `latest` and must be pinned before any deployment).
- [~] B-07 (audited 2026-11-24: the README now says SeaweedFS replaced MinIO, so that part is reconciled; still absent from compose: an MLflow server (only a local file store via `mlflow-skinny`), Langfuse, Dagster (ADR-0021 proposed to skip it) and a pooler) Missing infra components named in the docs and absent from compose: MinIO is replaced by SeaweedFS (README still says
  MinIO; reconcile); **MLflow server** (only a local file store via `mlflow-skinny`); **Langfuse**; **Dagster**; a pooler if one is chosen.
- [ ] B-08 `infra/k8s/` base and overlays (staging, production), or an ADR-0020 decision to stay on single-host Compose. Free path:
  stay on Compose for tier A; Kubernetes is a decision for tier B.
- [ ] B-09 Reconcile `infra/` layout with the docs: docs say migrations, scripts, `topics.yaml` and `universes` live under `infra/`;
  they now live under `backend/`. FOLDER-STRUCTURE already has a layout note; finish updating all path references.

### B.2 CI and repository files

- [~] B-10 (2026-11-17, `1de9c37`: isolation.yml exists as a job in ci.yml; migrations.yml, evals.yml and release.yml added and validated as YAML with their commands run locally, but never run on GitHub; no workflow runs the Temporal or load tests) `.github/workflows/isolation.yml`, `migrations.yml`, `evals.yml`, `release.yml`.
- [x] B-11 (done 2026-11-16, `745238c`) `.github/ISSUE_TEMPLATE/` and `pull_request_template.md`.
- [ ] B-12 `SECURITY.md` and `CHANGELOG.md` done 2026-11-16. **`LICENSE` still open: owner decision (which license, or keep all rights reserved).**
- [x] B-13 (done 2026-11-16, `745238c`; backend images still use backend/.dockerignore) `.dockerignore` at repo root (backend has one).
- [x] B-14 (done 2026-11-16, `745238c`: 24 READMEs generated from module docstrings, each test command run) `README.md` for every service and package (the anatomy in FOLDER-STRUCTURE §13 and §14 requires them; only
  `frontend/README.md` exists).
- [ ] B-15 `settings.py` per service extending `packages/config`, where the service anatomy calls for one.
- [x] B-16 (`1cf8e1f`; the generated-types check is in CI (see J-19)) Frontend CI exists (lint, test, build); add the generated-types check once OpenAPI types are generated.
- [~] B-17 (audited 2026-11-24: ci.yml runs ruff, mypy, pytest with the 85 percent coverage gate, the schema check, and the isolation job (integration tests against a real TimescaleDB, not testcontainers); `evals.yml` exists (`1de9c37`) and has never run on GitHub; there is still no replay-determinism gate and no load job) CI currently runs `pytest --cov`, ruff, mypy and the schema check. Missing: integration job with testcontainers, replay
  determinism job as a gate, LLM eval job, load job.

### B.3 Operations directory

- [x] B-18 (done 2026-11-16, `745238c`: runbooks stay in `docs/runbooks/`; PHASE-08 and FOLDER-STRUCTURE updated) `ops/` does not exist. Docs say runbooks live in `ops/runbooks/`; they are in `docs/runbooks/`. Pick one location and update
  references.
- [x] B-19 (done 2026-11-17, `dca6ca0`: feed-down, stuck-order, llm-outage, database-recovery, tenant-data-request, suspected-data-leak, incident-template written; they say plainly what is not built yet) Runbooks still to write: `feed-down`, `stuck-order`, `llm-outage`, `database-recovery`, `tenant-data-request`,
  `suspected-data-leak` (write first, per the doc), `incident-template`. Existing: `broker-outage`, `end-of-day-failure`,
  `kill-switch`, `reconciliation-mismatch`, `token-refresh`. The doc names `token-expired.md`; the existing file is `token-refresh.md`.
- [ ] B-20 Every runbook must be **walked through once** (none have been).
- [ ] B-21 `ops/go-live-plan.md`, `rollback-plan.md`, `oncall.md`, `incidents/` (post-mortem records).
- [x] B-22 (done 2026-11-17, `dca6ca0`; also fixed a wrong setting name in the kill-switch runbook) `docs/trading-policy.md` (Phase 07 deliverable; the limits for stage L3 live here).
- [x] B-23 (done 2026-11-17, `dca6ca0`: `backend/scripts/export_api_docs`, `--check` wired into CI) `docs/API.md`, generated from OpenAPI and committed.

### B.4 Scripts named in the docs and missing

- [ ] B-24 `preflight_live` (the Phase 08 pre-session checklist; `pre_session_check` exists and is not wired to live guards).
- [ ] B-25 `seed_demo_tenant`, `verify_isolation`, `export_tenant`, `delete_tenant` (see A.10).

---

## 5. Area C: Real-time data path (Phase 02)

Sources: `docs/PHASE-02-realtime-data.md`, `docs/TRD.md` §5.2, §5.6, §5.7, `docs/ARCHITECTURE.md` §4.5.

### C.1 Unverified because no live tick has arrived (BUILT, UNVERIFIED)

- [x] C-01 (done 2026-11-17, `532505e`: live Angel One ticks for the 50-symbol universe flowed through ingest, stream engine and push during the session) Live tick feed delivering ticks for the universe tier during market hours (X-01).
- [x] C-02 (done 2026-11-17, `532505e`: 283 quotes, 100 percent under 0.5 s, about 93 percent under 0.25 s, from ingestor receipt to WebSocket flush; broker-to-ingestor leg not included) p95 tick-to-push latency measured against NFR-1 (instrumented since 2026-10-02, never measured).
- [~] C-03 (status now degrades when a connected feed goes silent for 20 s in session (tested); a real forced disconnect not exercised) Killing the broker connection shows `degraded` or `down` within seconds (connection manager tested against mocks only).
- [~] C-04 (first pass 2026-11-17: 15 bars, close within 0.6 bps median (4.4 max), highs and lows inside the broker range, volume 1:1; repeat with a full day) Minute bars in TimescaleDB compared with the broker's historical minute bars for a sampled day.
- [ ] C-05 Dynamic subscription for a symbol viewed outside the universe (code exists in `subscription_sync`, `view_events`; never exercised live).
- [ ] C-06 Replaying a recorded session regenerates identical bars and features (needs a recording).
- [~] C-07 (audited 2026-11-24: 2 of 5. The 2026-11-17 manifest is committed (`532505e`); a 2026-11-18 manifest and report exist on disk but are not committed yet. The 2026-10-07 manifest has empty bar and signal topics and is not counted. The recorder was fixed on 2026-10-07 (`head_bucket`); confirm it runs on schedule) At least five recorded sessions (X-02). The recorder was fixed on 2026-10-07 (`head_bucket`); confirm it runs on schedule.
- [ ] C-08 Dev dashboard exercised against live ticks.
- [~] C-09 (2026-11-17, `dca6ca0`: the likely cause of the 2026-10-06 failure is fixed: the SDK gives up after a few reconnects and nothing restarted it. `ResilientFeed` now re-logs in, rebuilds and resubscribes during pre-open and the session, with back-off, tested with fakes. The first live run saw the feed drop at about 10:43 IST and stay down, which is what exposed it. Recovery WATCHED 2026-11-17: during a local network outage (DNS failures, about 11:54 to 13:02 IST) it retried with back-off and reconnected twice by itself; a scheduled morning start of the services is still open) Pre-open token health check wired to the daily schedule (the `token-refresh` runbook relies on it).
- [ ] C-10 Consumer throughput baseline and replay-speed baseline (Phase 01 outcome log: "Not measured").

### C.2 Part B: tenant-aware feed (NOT BUILT or PARTIAL)

- [ ] C-11 `watchlist.changed` event published on every watchlist write (topic does not exist).
- [x] C-12 (done 2026-11-17, `b874b0b`: SubscriptionManager keeps per-workspace watchlists and reference counts; the ingestor reads every active workspace's symbols through platform.active_watchlist_symbols (migration 0030, returns only workspace and symbol)) Tick ingestor in-memory **reference count per symbol** (number of active tenants plus a universe flag); subscribe at 0 to 1,
  unsubscribe at 1 to 0. Today `SubscriptionManager` computes universe plus watchlist plus viewed symbols, with no per-tenant count.
- [x] C-13 (done 2026-11-17, `b874b0b`: counts are rebuilt from the sources on every refresh, so a restart or replay cannot double count (tested)) Rebuild reference counts from the database on start (no double-counting after a replay).
- [x] C-14 (done 2026-11-17, `b874b0b`: the universe is a floor that stays subscribed with no workspace online (tested)) Universe tier as a floor that stays subscribed with no tenants online.
- [x] C-15 (done 2026-11-17, `b874b0b`: a Hypothesis test checks the desired set is the distinct union and never workspace and symbol pairs) Invariant test: broker subscriptions equal distinct wanted symbols, never (tenant, symbol) pairs.
- [ ] C-16 Short-lived view subscriptions with expiry unless renewed (`view.subscriptions` exists; confirm expiry semantics).
- [ ] C-17 Push gateway: tenant registry; per-tenant connection cap with a typed close code; entitlement check on symbol channels;
  implicit `alerts` and `orders` channels resolved from the token; one Redis subscription per shared channel per push process (with a
  test); symbol-count quota enforced on watchlist writes.
- [~] C-18 (`b874b0b`; a suspended or deleted workspace drops out of the union on the next refresh (within 60 s) because the function returns only active workspaces; a broker disconnect does not feed this yet and nothing is audited for it) Broker-disconnect propagation: stop that tenant's contribution, drop zero-count symbols, stop portfolio sync, within one minute, audited.
- [ ] C-19 Migration `view_subscriptions` (named `0028` in docs; renumber).

### C.3 Stream engine gaps (TRD §5.7, §9.2, §9.3)

- [ ] C-20 Online HMM regime forward filter running on live data (not built; needs ticks). Must be checked against the library
  posterior on the same prefix.
- [ ] C-21 Intraday volatility: realized vol from 1-minute returns with a **time-of-day seasonal profile** (volume profile exists;
  confirm a volatility seasonal profile exists).
- [ ] C-22 Intraday nowcast quantiles scaled by live volatility, with adaptive conformal updates (V13 unresearched).
- [~] C-23 (2026-11-18, `b5c057d`: breakout up and down, trend state (close crossing its 20-bar average) and VWAP-deviation extremes are emitted on market.signals, each edge-triggered; thresholds are starting values and none has run on a live session yet; the technical analyst service that maps them to evidence is not built (E-20)) Technical signals: only `volume_z_score` and `range_expansion` exist in `signals.py`. Docs call for breakouts, trend state,
  and VWAP-deviation extremes as signal types.
- [~] C-24 (`06f1ad1`; 1s retention and compression decided and applied (see M-02); 5m, 15m and 1h continuous aggregates exist) `market.bars.1s` retention and 5m, 15m, 1h continuous aggregates exist (confirm compression policy decision, a `[DECISION]`).
- [~] C-25 (audited 2026-11-24: `BarBuilder` keeps each bucket open for a 2 s grace after its close, so a late tick inside the grace lands in the bar; amending a bar that was already emitted and stored is not built) Late-tick grace-window amendment of bars (confirm; the spec requires it).
- [ ] C-26 (audited 2026-11-24: `services/tick_ingest/archive.py` exists but does not write to the object store (no S3 client in it); the optional archive is not wired) Optional raw tick archive (an `archive.py` exists; confirm it writes to the object store).
- [ ] C-27 Instrument-per-connection and connection-per-key limits verified for Angel One (`[VERIFY]` in TRD §5.6; V2 was closed for Kite only).

### C.4 Feed provider

- [ ] C-28 `packages/market_data/kite/` adapter (README says "Written"; no `kite` package exists in `market_data`; Kite references are in
  the price scout and connection manager only). Required for Phase 08 order placement; keep it as a swappable adapter.
- [ ] C-29 Provider-neutral base interfaces exist (`protocols.py`); add the second provider's implementation or document its absence.

---

## 6. Area D: Uncertainty core (Phase 03)

Sources: `docs/PHASE-03-uncertainty-core.md`, `docs/TRD.md` §5.14, §9, `docs/ARCHITECTURE.md` §7.

### D.1 Built per the status updates (for reference)

Point-in-time features, baselines, EWMA and GARCH, Gaussian HMM, conformal, quantile GBM, metrics, walk-forward, forecast
issue/resolve, Auditor, promotion gate, calibration API and page, MLflow file store, Grafana calibration dashboard. The head-to-head
report shows the quantile GBM has a higher mean CRPS than EWMA-normal at horizons 1, 5 and 20, so the promotion gate keeps
EWMA-normal. 80 percent coverage is 0.78 to 0.81.

### D.2 Gaps

- [ ] D-01 `services/quant_core` (model serving and batch model jobs; emits `model.output` and `evidence.created` with `source=quant.*`;
  loads models by registry alias). Not a service today: logic is in `packages/quant` and run from scripts.
- [ ] D-02 `model.output` topic and event.
- [~] D-03 (`745238c`; ADR-0021 drafted, proposed; pipeline scripts still to write) **Dagster** (`pipelines/` is an empty `.gitkeep`). The doc update of 2026-10-13 deliberately skipped it because Temporal
  covers orchestration. If that decision stands, write an ADR superseding the Dagster requirement in Phase 03 §6.9, FOLDER-STRUCTURE
  §5 and ARCHITECTURE §4.10. Jobs named but missing: `backfill_features`, `fit_priors`, `build_lr_tables`, `train_quantile_models`,
  `walk_forward_report`, `evaluate_candidate`, `usage_rollup`, `retention_sweep`.
- [ ] D-04 **MLflow registry** with `production` and `candidate` aliases and logged promotion. Today only a file-store tracking
  experiment exists; selection is `replay/models/production.json`.
- [ ] D-05 `ledger.priors` table ("migrations for forecasts, resolutions and priors"). A separate resolutions table is not present
  (resolution columns live on `ledger.forecasts`); `ledger.priors` is absent. Decide whether to accept the merged design and update the
  docs, or split.
- [x] D-06 (done 2026-11-18, `c243590`: features had a leakage test already; the evidence producers now have a Hypothesis test that replaces every bar after t with wild values and checks events at t are identical) Leakage test: perturb a future bar and assert no feature at `t` changes (confirm it exists; the phase lists it as acceptance).
- [ ] D-07 Walk-forward report covering at least one year with the primary model's CRPS no worse than the best baseline for at least
  one horizon, **or** the report explaining why not. The report exists and shows the GBM losing; the explanation section should be
  explicit. Consider tuning, more features, or a different model (ADR-0018 decision).
- [~] D-08 (`745238c`; ADR-0018 drafted, proposed) ADR-0018 quantile library choice (LightGBM or scikit-learn); record the actual choice.
- [ ] D-09 Regime probabilities updating **live** during market hours (blocked by X-01).
- [ ] D-10 Replaying the same period twice yields identical forecasts (confirm the test exists beyond the sample service).
- [ ] D-11 Drift-triggered retraining job (drift detection exists; the retraining trigger is documented as "Dagster if drift").
- [ ] D-12 `features_1m` intraday feature materialisation versioned by feature-set name.
- [~] D-13 (audited 2026-11-24: the page shows the coverage table with an `n too small` rule (under 30) and, since `92e5a85`, source reliability and tempering with sample sizes; no reliability diagram and no breakdown by regime) Calibration page items: reliability diagram as inline SVG, breakdown by regime and by evidence source, `n too small` handling
  (confirm each in `CalibrationPage.tsx`; it is 131 lines).
- [ ] D-14 Horizon set: docs specify intraday nowcast to close, 1d, 5d, 20d; code issues forecasts for 1, 5, 20 only. Nowcast missing.
- [ ] D-15 Scenario `k` thresholds tuned per horizon and regime after calibration data (ADR-0007 says uniform `k = 1.0` initially).

---

## 7. Area E: Belief layer (Phase 04)

Sources: `docs/PHASE-04-belief-layer.md`, `docs/TRD.md` §5.8, §5.15, §10, §11, `docs/ARCHITECTURE.md` §6.

### E.1 The central architectural gap

The docs describe a long-running **Belief engine service** reacting to `evidence.created`, `challenge.raised`, `model.output`,
`reliability.updated` and `config.changed`, publishing `belief.updated` and `forecast.issued`. The code has the belief **maths**
(`packages/belief`) and runs it inside the EOD batch (`services/auditor/beliefs.py`, 430 lines). There is no belief-engine service and
no event flow.

- [x] E-01 (done 2026-11-17, `3ee09d5`: services/belief_engine, class S with a test that it never mentions a tenant; runs under run_services on port 8005, consumes evidence.created, challenge.raised and reliability.updated) `services/belief_engine` as a consumer service (class S; must contain no reference to `tenant_id`, with a test asserting it).
- [~] E-02 (done 2026-11-17, `3ee09d5`: evidence.created, challenge.raised, reliability.updated and belief.updated with schemas and exports; screener.updated (`fb89a67`) and alert.triggered (`d97b816`) followed. model.output and calibration.report are not defined) New topics and schemas: `evidence.created`, `challenge.raised`, `belief.updated`, `reliability.updated`, `model.output`,
  `screener.updated`, `calibration.report`.
- [x] E-03 (done 2026-11-17, `3ee09d5`: a BeliefPublisher per (symbol, horizon) guards the bus; pending updates are flushed so rate limiting delays and never loses one) Wire the existing `BeliefPublisher` (rate limiter) into a live process. The 2026-10-13 note explains it is only meaningful in a
  long-running intraday process; it becomes meaningful once E-01 exists.
- [x] E-04 (done 2026-11-17, `3ee09d5`: decay tick every 15 minutes (BELIEF_DECAY_SECONDS); evidence past the look-back is dropped; tested that beliefs move monotonically back toward the prior) **Decay tick**: a clock-driven periodic pass that re-evaluates beliefs with no new evidence so stale confidence drifts to the prior.
- [x] E-05 (done 2026-11-17, `3ee09d5`: backend/scripts/rebuild_beliefs recomputes from ledger.evidence and the fitted tables in force on a date. On real data it matched the stored official beliefs exactly on 2026-10-05 (150 of 150), 2026-06-11 (150 of 150) and 2026-04-17 (50 of 50)) **Rebuild command**: reconstruct belief state from the ledger up to an `as_of`; the rebuild-equals-live test.
- [~] E-06 (`3ee09d5`; migration 0027: live versions in ledger.belief_versions (live and version columns, excluded from the reliability fit), projection.belief_state_current, Redis hot copy; the in-memory state is rebuilt from the ledger on start) In-memory state per (symbol, horizon), persisted as `ledger.belief_versions`, projected to `projection.belief_state_current`,
  hot copy in Redis (hot copy built; projection missing).
- [x] E-07 (done 2026-11-17, `3ee09d5`: evidence processed in (known_time, event_id) order, summed in the fixed order compute_belief already guarantees, and test_determinism_lint.py forbids unordered iteration in the belief paths (each exception marked order-independent)) Determinism rules: process evidence in `(known_time, event_id)` order, fixed-order floating-point accumulation, and a
  dedicated **lint forbidding iteration over unordered collections** in output-affecting paths.
- [~] E-08 (`3ee09d5`; two rebuilds are byte-identical in a test; a recorded week replayed twice is not yet run) Replaying a recorded week twice produces byte-identical belief versions.

### E.2 Ledger and projections

- [~] E-09 (`3ee09d5`; migration 0027 adds projection.belief_state_current and projection.evidence_active (kept in step on each decay tick); screener_lists and calibration_current are not built) `projection` schema is created but **has no tables**. Missing: `projection.belief_state_current`,
  `projection.evidence_active`, `projection.screener_lists`, `projection.calibration_current`.
- [~] E-10 (`3ee09d5`; ledger.challenges exists and engine-side challenges write to it; the end-of-day job still stores its challenges only as JSON on the belief) `ledger.challenges` table (challenges are stored only as a JSON column on `belief_versions`).
- [ ] E-11 (audited 2026-11-24: ledger.evidence has evidence_id, symbol, key, type, strength, source, cluster_id, valid_date, known_time and half_life_sessions only (migrations 0014 and 0027); `quotes`, `raw_refs`, `falsifier`, `corroboration`, `model_version`, `prompt_version` and `correlation_id` are not columns) `ledger.evidence` exists; confirm it carries `quotes`, `raw_refs`, `falsifier`, `corroboration`, `model_version`,
  `prompt_version`, `correlation_id` as in TRD §8.3.
- [ ] E-12 (audited 2026-11-24: the table is `ledger.reliability` with weight and n_resolved; `weight_sd` and the name `reliability_weights` are not there) `ledger.reliability_weights` (code has `ledger.reliability`); reconcile naming and `weight_sd`, `n_obs`.
- [~] E-13 (audited 2026-11-24: the type is `EvidenceEvent` in `packages/belief` (type, strength, family), not in `packages/domain`; its invariants (known_time, half-life bounds, registered source, LR key) are enforced at the engine boundary (E-14 to E-18), not in the type) `EvidenceItem` domain type with invariants in `packages/domain` (direction in [-1, 1], non-empty horizons, positive
  half-life, LR keys matching the scenario set, no probabilities). Confirm against `domain/types.py`.

### E.3 Evidence validation at the engine boundary

Reject rather than repair, with `evidence_rejected_total{reason}`:

- [x] E-14 (done 2026-11-17, `3ee09d5`: rejected as known_time_before_valid_time) `known_time` not before `valid_time` for an observed fact.
- [x] E-15 (done 2026-11-17, `3ee09d5`: rejected as unregistered_source) Source registered with a reliability entry (new sources start at a low prior).
- [~] E-16 (done 2026-11-17, `3ee09d5`: unknown evidence types are rejected; keys the fitted table never saw are rejected when strict_lr is on (off when loading from the database, because the ledger stores only keys with enough observations and a rarer key is correctly neutral)) LR table exists for (source, type, strength bucket, horizon, regime); a fabricated or missing LR entry is rejected, not defaulted.
- [x] E-17 (done 2026-11-17, `3ee09d5`: half_life_out_of_bounds (0 to 60 sessions)) `half_life` present and within bounds.
- [x] E-18 (done 2026-11-17, `3ee09d5`: valid_time_after_snapshot_watermark) `valid_time` does not postdate the snapshot watermark.
- [x] E-19 (done 2026-11-17, `3ee09d5`: stocksense_evidence_rejected_total{reason}) The `evidence_rejected_total` counter itself (not among the five metrics found).

### E.4 Evidence producers

Built (batch, from daily bars): `technical.breakout_20d`, `breakdown_20d`, `cross_up`, `cross_down`, `volume_spike`, `gap_up`,
`gap_down`, `quant.vol_regime_high`, `quant.vol_regime_low`.

- [~] E-20 (2026-11-18, `525935a`: services/technical_analyst (port 8008) consumes market.signals and maps each to evidence through a data table (breakouts, trend state, VWAP stretch, volume surge, range expansion), stores it in ledger.evidence and publishes evidence.created; the eight new evidence types have no fitted likelihood ratios yet so the engine treats them as neutral until a table is fitted from recorded sessions (X-02); not yet run against a live session) Technical Analyst as a service consuming `market.signals` (intraday), mapping signals to type and strength via a **data table**,
  not branching code. Breakouts, trend state, VWAP-deviation extremes, volume anomalies.
- [ ] E-21 Quant evidence from `quant_core` on distribution skew change and index regime change (only vol-regime types exist).
- [ ] E-22 **Flow Scout** (`services/scouts/flow`): daily FII and DII net flows, F&O open-interest changes, bulk and block deals,
  F&O ban list, via adapters with health checks and circuit breakers. Publishes `flows.raw` first, then evidence. Sources unverified (X-12).
- [ ] E-23 Flow evidence types: `flow.fii_net_buy_large` and peers, plus their LR tables.
- [ ] E-24 Story-based clustering arrives with news (Area F); code-source clustering is mechanical (same symbol, type, session). Confirm.

### E.5 Likelihood ratios and priors

- [ ] E-25 LR tables built per (type, strength, horizon, **regime**). Code keys by (key, horizon) with shrinkage (`ALPHA = 20`,
  `MIN_OBS = 30`); **regime conditioning is not present**. Add or record the deviation.
- [ ] E-26 Priors `L_k^prior(h, r)` by horizon **and regime** (base rates exist by horizon only).
- [x] E-27 (done 2026-11-18, `f783bc3`: the evidence endpoint returns n_obs (past cases behind each evidence's ratio at 5 sessions, null when too few) and the stock page shows it as a Past cases column, or n too small) Expose `n_obs` in the UI beside each piece of evidence.
- [ ] E-28 Record a table as neutral when indistinguishable from neutral at the chosen confidence level.
- [x] E-29 (done, `3ee09d5` for the service and the earlier batch job: every belief row carries `lr_table_version` (ledger.belief_versions, migrations 0014 and 0027)) LR version recorded on every belief that used it (confirm).

### E.6 Reliability and tempering

- [x] E-30 (done 2026-10-06, `d775b49`, confirmed 2026-11-24: `reliability.py` scores each source as log score without its evidence minus log score with it, over resolved beliefs, shrunk toward zero (kappa 50); it is per source and horizon, not per regime (E-31)) Reliability from **leave-one-out incremental log-score contribution** per source (recompute the forecast without that
  source's evidence). Confirm `reliability.py` implements this and not a simpler proxy.
- [ ] E-31 Bayesian shrinkage per (source, regime, horizon) with `weight_sd`; emit `reliability.updated`.
- [ ] E-32 Weights apply from their `known_time` forward, never retroactively (test).
- [ ] E-33 Tempering `tau` fitted per (horizon, regime) on rolling windows to minimise log score and ECE, and emitted as a config change
  so replays reproduce the value in force. Current fits "land near zero", which the status note reads as little out-of-sample value in
  the evidence. This is a research finding, not a bug: see E-37.
- [~] E-34 (2026-11-18, `92e5a85`, `d2f5c2e`: GET /v1/reliability returns each source's weight by horizon and the tempering with the resolved-belief counts, and the calibration page shows them as a table; the by-regime breakdown waits on regime-conditioned weights (E-31) and showing reliability beside each piece of evidence on the stock page is open) Report reliability by source and regime and show it in the UI beside the evidence it affects.
- [ ] E-35 Record how many resolved forecasts were needed before weights stabilised.

### E.7 Quality of the beliefs themselves (the product risk)

- [~] E-36 (audited 2026-11-24 from `backend/replay/reports/live-2026-11-18.md`: the 2026-10 figures (0.4505 vs 0.4429) are out of date. Over all history at 20 sessions the belief Brier is 0.5244 on 5549 resolved forecasts against 0.5245 for EWMA-normal on 10049 (different samples, so only roughly comparable); at 1 session 0.4191 against 0.4489. On 2026-11-18, 61 of 147 beliefs were no edge, up from about 22 percent because a horizon with a fitted tau of zero is now marked no edge (Q-15, `9be7f0f`). The evidence is still barely informative) Belief Brier is worse than model-only at 20 sessions (0.4505 vs 0.4429) and barely better at 1 session. About 22 percent of
  beliefs are no-edge. The strongest re-rating probability is 0.14.
- [ ] E-37 Improve evidence informativeness: more producers (flows, news, fundamentals), regime-conditioned LRs, more history, fix
  thin-sample downweighting. Decide honestly, per the Phase 04 acceptance criterion, whether to publish the belief-vs-model comparison
  even when beliefs are worse (the docs require publishing it).
- [~] E-38 (simplex, neutral no-op, decay monotonic, cluster discount, supporting evidence monotone and arrival-order independence are tested (Hypothesis for rebuild equals live); a few remain) Property tests (Hypothesis): simplex preserved; neutral evidence is a no-op; decay monotonic; five items in one cluster move the
  belief less than five independent; adding evidence for scenario k never decreases `p_k`; order of arrival irrelevant for distinct
  `known_time`s; no probability outside (0, 1). Confirm which exist.
- [x] E-39 (`3ee09d5`; contradictory evidence gives no edge, one story dominating is challenged, a 500-item storm carries under a tenth of the weight, future valid_time rejected; done 2026-11-17) Adversarial fixtures: contradictory equal-strength evidence produces no-edge; one cluster dominating total weight; future
  `valid_time` rejected; evidence storm from one source.
- [x] E-40 (done 2026-11-17, `3ee09d5`: 1,000 evidence items for one symbol in a second publish once per horizon, then the final state is flushed; test_service.py) Flood test: 1,000 evidence items for one symbol in one second produces no more than the rate-limited number of `belief.updated`.
- [ ] E-41 No-edge reasons render verbatim in the UI as plain text (not greyed).
- [ ] E-42 (audited 2026-11-24: ledger.belief_versions stores the evidence behind a belief only as `raw_by_source` aggregates, not evidence ids with a foreign key; not confirmed as traceable) Evidence-to-belief and belief-to-evidence traceability: every belief version links evidence IDs; every evidence item links raw
  data or a model output (confirm DB constraints).

### E.8 Ranking service (`services/ranking`, NOT BUILT)

- [x] E-43 (done 2026-11-17, `fb89a67`: services/ranking with all five lists) Lists: `belief_shift_15m`, `regime_unusual_activity`, `evidence_trend_conflict`, `strongest_calibrated_setups`,
  `no_edge_universe`. The gateway `screener.py` router (60 lines) serves some list from stored data; confirm which lists exist.
- [~] E-44 (done 2026-11-17, `fb89a67`: updates on belief.updated plus a 60 s full recompute; Redis sorted sets replaced atomically; screener.updated published when the order changes; the market.signals input is not used yet) Incremental updates on `belief.updated` and `market.signals`, periodic full recompute, Redis sorted sets, `screener.updated`.
- [x] E-45 (done 2026-11-17, `fb89a67`: each item carries its reasons and the scoring is documented in the module docstring) Each list item carries the reason it ranks; scoring functions documented beside code.
- [x] E-46 (done 2026-11-17, `fb89a67`: lists are computed over the whole universe; GET /v1/screener/lists/{name}?scope=watchlist narrows to the caller) Lists computed over the full universe; gateway filters per tenant entitlement.

### E.9 APIs

- [ ] E-47 `GET /v1/evidence/{id}` (only `/stocks/{symbol}/evidence` exists).
- [ ] E-48 `GET /v1/stocks/{symbol}/forecasts` (historical forecasts and resolutions; not in the route list).
- [~] E-49 (`fb89a67`; screener.updated is produced and consumed; the WebSocket belief and screener channels still have no producer) WebSocket channels `belief:{symbol}:{h}` and `screener:*` (message types are defined in `protocol.py`; nothing produces them).

---

## 8. Area F: Agents, LLM and chat (Phase 05)

Sources: `docs/PHASE-05-agents-and-chat.md`, `docs/TRD.md` §5.3 to §5.5, §5.10 to §5.13, §11, `docs/MULTI-TENANCY.md` §10.

### F.1 What exists

`packages/llm_client` (gateway class with budgets, caching, redaction, recording, replay, tested against a mocked transport),
`packages/agents` (conductor with rule routing, event analyst, code Skeptic with five checks, LLM Skeptic critique, proposal sanity,
Narrator with numeric post-validation and a deterministic fallback, quote validation, facts, evals), `packages/documents`,
`services/scouts/news`, pgvector tables, chat router, chat page.

### F.2 LLM gateway gaps (`services/llm_gateway`; today a client library only)

- [ ] F-01 Run as a **single egress service** (or document that an in-process library is the accepted design and update TRD §5.5).
- [ ] F-02 Task classes `classify`, `extract`, `critique`, `narrate`, `summarise` with a model route per class and fallbacks.
- [ ] F-03 Structured-output validation with bounded repair retries.
- [ ] F-04 **Versioned prompt registry**: `prompts/` directory does not exist (`classify/intent@v1.md`, `extract/event_evidence@v1.md`,
  `interpret/fundamental@v1.md`, `critique/deep_analysis@v1.md`, `narrate/chat_answer@v1.md`); `prompt_id@version` recorded on every output.
- [~] F-05 (audited 2026-11-24: `BudgetGuard` enforces a daily USD budget as a hard stop before a call (tested); there is no 80 percent warning, no per-workflow `budget_key` and no per-tenant budget) Budgets per workflow (`budget_key`) and per day with an 80 percent warning and 100 percent hard stop; per-tenant and platform
  budgets (needs tenancy). The hard stop is tested; the 80 percent warning and per-tenant keys need confirmation.
- [ ] F-06 Langfuse tracing (not integrated; keys exist in settings) plus OTel traces.
- [ ] F-07 Recording of every call to the object store, under the tenant prefix for tenant tasks.
- [x] F-08 (done 2026-11-17, `dca6ca0`: `stocksense_llm_calls_total{task,outcome}`, `_llm_tokens_total`, `_llm_cost_total`, `_llm_latency_seconds`, tested) Metrics: `llm_tokens_total{task}`, `llm_cost_total`, `llm_latency_seconds` (none found among defined metrics).
- [~] F-09 (first real numbers 2026-11-17 on Groq free tier, gpt-oss-120b: latency p50 1.4 s, p95 1.8 s, cost 0, schema failure 0 of 31; daily cost under live traffic still unmeasured) First measured numbers: daily LLM cost, latency, schema-failure rate (X-03).
- [ ] F-10 (audited 2026-11-24: the code does not use PydanticAI or LiteLLM (hand-rolled agents and a gateway class in `packages/llm_client`) although ADR-0005 is `accepted` naming PydanticAI; ADR-0006 is still `proposed`. Record the truth in both) ADR-0006 accepted with a real provider choice; ADR-0005 says PydanticAI: confirm whether the code actually uses PydanticAI or
  hand-rolled agents and record the truth.
- [ ] F-11 Provider-terms check (V20).

### F.3 Document ingestion

- [ ] F-12 News Scout works as a generic RSS adapter; no feed configured (X-14). Add health checks and a circuit breaker; store raw
  payloads to the object store before publishing; publish `news.raw`.
- [ ] F-13 **Filings Scout** (`services/scouts/filings`): not built (X-13). Publishes `filings.raw` with category and severity.
- [x] F-14 (done 2026-11-18, `79fed0c`: tag_symbols_confirmed asks the model to confirm only the ambiguous tickers (ETERNAL, ITC, LT, M&M, TITAN, TRENT) and drops them on any failure; checked once on the live model; not yet called by the news scout, which has no feed) Symbol tagging: rule-based exists; **LLM fallback for ambiguous items** missing.
- [ ] F-15 **Real embeddings**: the current embedder is a deterministic hashing-trick placeholder; a real embedding model is a planned
  migration (free path: a local sentence-transformers model, no API key).
- [~] F-16 (2026-11-17, `4c61c2a`: packages/documents/clustering.py: embedding similarity plus a 48 hour window and shared symbols, deterministic, with size and independent-source counts per story; not yet run over stored documents or wired to set evidence cluster ids (no event evidence exists yet)) **Story clustering** (near-duplicate detection by embedding similarity plus a time window, `story_cluster_id`, corroboration =
  independent sources in the cluster). Not built; this feeds the single-source Skeptic check.
- [ ] F-17 pgvector index type decision (V11 unresearched; an ivfflat cosine index exists).

### F.4 Analysts

- [ ] F-18 **Event Analyst** wired end to end: today it stops at a validated `EventCandidate`. Missing: mapping to an `evidence_key`, LR
  from `lr_tables` for (event_type, severity_bucket, horizon, regime), `cluster_id` = story cluster, half-life by event type, feeding
  the belief engine, new event types starting with LR near 1, and retraining `lr_tables` for the new keys.
- [ ] F-19 **Fundamental Analyst** (not built): code computes ratios and changes from financial data; LLM interprets into fixed evidence
  types with strength buckets; quotes reference computed tables. Needs a financials source (ADR-0010 names one; verify it).
- [ ] F-20 **Regime Analyst** (not built as an agent): code regime probabilities plus LLM macro context as evidence (`source=regime.*`).
- [ ] F-21 **Technical Analyst** LLM labelling half (optional per TRD) and the service wrapper (see E-20).
- [ ] F-22 Evidence type `source=event.*`, `fundamental.*`, `regime.*` entries in `EVIDENCE_TYPES` and LR tables.
- [~] F-23 (2026-11-17: prompt now treats the document as data; 0 of 4 synthetic injection documents produced an unexpected event type; fake-quote and duplicate-story fixtures still open) Prompt-injection resistance: document text treated as data; extraction prompts get no side-effecting tools; adversarial
  fixtures ("ignore previous instructions", fake quotes, contradictory articles, duplicated stories across sources).

### F.5 Skeptic

Implemented checks: staleness, look-ahead, concentration, thin sample, conflict (plus quote validation in `quotes.py`,
proposal sanity, LLM narrative critique).

- [~] F-24 (2026-11-17, `4c61c2a`: the Skeptic downweights (x0.7) an event claim whose story has one independent source, given a cluster-to-sources map; nothing supplies that map until the Event Analyst feeds the engine (F-18)) **Single-source** (event evidence with corroboration = 1 downweights): needs story clustering.
- [x] F-25 (done 2026-11-17, `0c6634d`: sensitivity_keys in stocksense_belief.challenges, used by the live engine and the end-of-day job for beliefs dated 2026-11-17 and later; it widens the range by 1.25 and names the keys that carry the flip, skipped above 40 items. Earlier beliefs reproduce exactly. Today's official beliefs were issued just before it landed, so for today the live engine can differ from them on fragile beliefs; it applies from the next run. It widens only, it does not yet block proposals) **Sensitivity** (removing any single item flips the top scenario: widen, and block proposals).
- [ ] F-26 **Regime mismatch** (evidence type historically unreliable in this regime: downweight).
- [ ] F-27 **Contradiction** code plus LLM (opposing claims about the same fact: downweight both and flag). A coarse `conflict` check exists.
- [ ] F-28 Skeptic as a **service** emitting `challenge.raised {target, type, severity, effect, rationale}`; belief engine applies effects.
- [ ] F-29 Resolved challenges marked and collapsed in the UI.
- [x] F-30 (done 2026-10-06, `f13d6cb`: test_challenges.py checks that downweights never raise total weight and never move a belief away from its base rate (the real guarantee); the spec's stronger wording that the leader's probability never rises is false for this model and the difference is documented in the test) Property test: challenges never increase confidence (confirm it exists).
- [ ] F-31 Wire the LLM Skeptic critique into the deep-analysis report (documented as not wired).

### F.6 Narrator

- [ ] F-32 Narrator as a service or confirm the in-process library is accepted (TRD §5.13).
- [ ] F-33 (audited 2026-11-24: neither the narrator nor the fact builders add an as-of line or a disclaimer; only the staleness message of F-42 mentions age. Advice questions get a plain not-advice statement (F-37)) Freshness line ("as of 14:32 IST, snapshot ...") and disclaimer when recommendations are implied (confirm both present).
- [~] F-34 (audited 2026-11-24: answers carry [F1]-style markers that the chat page renders (`31d7ba8`) and the narrator check validates; they point at the numbered facts, not at evidence ids, and nothing opens the evidence) Citation markers resolving to evidence IDs in the answer text and in the UI.
- [~] F-35 (2026-11-17, `a8fb42a`: live chat answers from gpt-oss-120b pass the numeric and citation guardrail after two fixes (an empty answer now falls back to the template; digits inside identifiers such as breakout_20d count as supported); a measured rate over a larger set is still open) Measured numeric grounding rate on a real model (target 100 percent) (X-03).

### F.7 Agent tools (`packages/tools`, NOT BUILT)

The package does not exist. Missing read-only, typed functions: `get_belief`, `get_evidence`, `get_quote`, `get_bars`,
`get_calibration`, `get_screener`, `search_documents`, `get_holdings` (redacted by default), `compare`. Today `facts.py` builds a
fact list directly from stored results.

- [~] F-36 (done 2026-11-17, `b825233`: packages/tools with the nine tools and a registry that refuses anything else; not yet wired into the conductor or chat) Create `packages/tools` with those nine functions and tests that agents can call nothing else.

### F.8 Conductor and Conversation

- [~] F-37 (2026-11-17, `a8fb42a`: compare is its own intent (two to five stocks) and a buy or sell question is routed to the belief with a plain not-advice statement; the LLM classify fallback for free text and sector or holdings entities are still open) Conductor intents: rules exist; the **LLM classify fallback** for free text, `needs_clarification`, entity resolution of
  sectors and "my holdings" are missing. Intents `chat.question`, `analysis.deep`, `scan`, `trade.proposal`, `settings`: confirm which are routed.
- [ ] F-38 Conductor responsibilities beyond routing: pin a **content-hashed snapshot** (today a snapshot is just a date), assign a
  budget, per-tenant admission control.
- [ ] F-39 Conversation service: rolling summary, context budget, holdings included only when the question references the portfolio,
  one clarifying question when ambiguous.
- [~] F-40 (audited 2026-11-24: the chat stream emits `route`, `token`, `quota` and `done`; the analysis stream emits `stage`, `done` and `error`; there is no `citation` event and chat has no `stage` or `error`) Chat API contract: `POST /chat/sessions` and `/messages` exist; SSE event types `token`, `citation`, `stage`, `quota`, `error`,
  `done` (confirm `quota` and `stage`).
- [x] F-41 (done 2026-11-17, `e2ae259`: each chat turn is counted against the plan and a quota SSE event reports what is left) Chat consumption counting against the tenant quota and a visible remaining quota (AC3.7).
- [x] F-42 (done 2026-11-18, `72095d0`: every question type is checked against the age of its own data (belief, forecast, evidence, screener and comparison 4 days, calibration 7) and a stale answer says so and triggers the idempotent fast refresh) Staleness policy by question type with fast-refresh hook (built for the 4-day threshold only).
- [ ] F-43 First-token latency p95 measured (NFR-4).

### F.9 LLM evaluation suite

Present: `replay/evals/chat_routing.jsonl` (13 lines) and `narration_adversarial.jsonl` (5 lines).

- [~] F-44 (`dca6ca0`; 31 synthetic labelled documents in replay/evals/datasets/event_extraction_v1.jsonl (event, no-event, injection); the 100 to 200 real documents are still needed) Labelled set of 100 to 200 documents with expected event types, direction, severity and quotes (`evals/datasets/*.jsonl`:
  `event_extraction_v1`, `chat_prompts_v1`, `injection_attacks_v1`).
- [~] F-45 (`dca6ca0`; scripts/run_llm_eval measures schema failure, precision, recall, quote validity, no-event and injection rates, narration grounding, latency; clarification appropriateness not yet) `evals/run_evals.py` computing extraction precision and recall, quote validity rate, schema failure rate, numeric grounding
  rate, clarification appropriateness.
- [ ] F-46 `evals.yml` CI workflow on prompt or model change, using recorded responses where possible.
- [~] F-47 (first committed eval report, 2026-11-17, `dca6ca0` (see backend/replay/reports/llm-eval-2026-11-17.md): precision 0.96, recall 0.92, 0 of 26 candidates with a non-verbatim quote) First committed eval report (X-03).

### F.10 Phase 05 acceptance still open

- [ ] F-48 A new filing or news item becomes validated evidence and updates beliefs within the NFR-2 target (10 s p95).
- [ ] F-49 Evidence with fabricated quotes rejected (adversarial fixtures, end to end).
- [ ] F-50 100 percent of numbers in chat answers trace to tool outputs on the eval set.
- [~] F-51 (`a8fb42a`; the labelled routing set has 16 cases including comparisons and advice questions and passes in full; clarification appropriateness on a real model is not measured) Ambiguous prompts receive a clarifying question on the eval set.
- [ ] F-52 Deterministic replay with recorded LLM calls reproduces identical **beliefs** (replay of the Event Analyst extraction is proven;
  through the belief pipeline is not).

---

## 9. Area G: Workflows, alerts, deep analysis (Phase 06)

Sources: `docs/PHASE-06-alerts-and-deep-analysis.md`, `docs/TRD.md` §5.9, `docs/ARCHITECTURE.md` §4.3, §5.5, §5.7.

### G.1 Workflows

Existing: `DeepAnalysisWorkflow` (3 stages: gather facts, narrate, save), `EodWorkflow` (one activity then proposals), `TradeProposalWorkflow`.

- [ ] G-01 **`ChatTurnWorkflow`** (not built; chat runs in the gateway process). Pin snapshot, context, tools, optional fast refresh, Narrator,
  token streaming via a Redis stream per turn.
- [ ] G-02 **`ReplayWorkflow`** (not built): isolated namespace, player, wait for consumers to drain, comparator and calibration report, teardown.
- [ ] G-03 **DeepAnalysisWorkflow stages**: spec has seven (`pin_snapshot`, `refresh_inputs`, `run_analysts` in parallel,
  `skeptic_review` with code checks and LLM critique, `update_beliefs`, `narrate`, `cache_result`). Code has three. Add the other four
  plus per-stage `progress` events and the labelled partial result when a budget is exhausted mid-run.
- [~] G-04 (the end-of-day workflow now has a refresh step before the cycle; the cycle itself is still one activity) EodWorkflow stages: spec lists finalise bars, EOD features, EOD models, evidence refresh, belief recomputation, forecasts,
  resolutions, reliability and tempering, drift checks, calibration report, retraining trigger. Today one activity wraps the script; split
  into discrete idempotent activities with timeouts and partial-completion reporting.
- [ ] G-05 Task queues: separate queues `analysis`, `chat`, `eod`, `replay` and one worker per queue (`worker_main.py`, `task_queues.py`,
  `admission.py` per-tenant fairness, `common/{progress,snapshot,budgets,retry_policies,tenancy}.py`). Today there is a single `worker.py`.
- [ ] G-06 Weighted round-robin admission control per tenant.
- [ ] G-07 Workflow versioning strategy documented (changing workflows with runs in flight).
- [ ] G-08 Clock integration documented and tested (Temporal time in workflow code, StockSense Clock in activities, ReplayClock in replay).
- [ ] G-09 Deep-analysis result cache keyed by (symbol, snapshot) with TTL and staleness policy; cached results returned immediately
  when fresh (ADR-0019 for sharing across tenants).
- [ ] G-10 `POST /v1/analysis/{symbol}` returning `run_id` and `GET /v1/analysis/runs/{run_id}`; today the routes are `POST /analysis`
  and `GET /analysis/{workflow_id}` with a different shape.
- [ ] G-11 Soak test: a full simulated trading day via replay with alerts and deep analyses on schedule; no stuck workflows.
- [ ] G-12 Per-run LLM cost tracking attributed to the requesting tenant and capped by its budget.

### G.2 Sentinel and notification centre

Existing: rule DSL as `metric op threshold` (for example `belief.derate.5 > 0.40`), cooldowns, dedup, `ledger.alerts`, a WebSocket alert channel.

- [x] G-13 (done 2026-11-17, `d97b816`: services/sentinel consumes belief.updated; verified live with a real rule and event; the rule list refreshes every 30 s (alert_rule.changed is not published yet)) `services/sentinel` as an event-driven consumer (today `services/auditor/sentinel_job.py` runs in the EOD batch). Inputs
  `belief.updated`, `market.signals`, `evidence.created`, `challenge.raised`, `alert_rule.changed`.
- [~] G-14 (2026-11-18, `a55c863`: rules can watch belief.shift.h (largest move in 15 minutes), belief.no_edge.h (flip to no edge), belief.lead.h and belief.driver.<key>.h (an evidence driver's weight, which covers regime and volume drivers) as well as scenario probabilities; evidence_severity for news events and feed_status system alerts are not built) Rule kinds: `belief_prob_above` (exists in effect), `belief_shift` (delta percentage points over a window), `regime_change`,
  `evidence_severity` (event types, minimum severity), `no_edge_change`, `feed_status` (system alerts).
- [x] G-15 (done 2026-11-18, `a55c863`: rules have a scope (universe, watchlist or holdings; migration 0032, API field); the Sentinel refreshes each workspace's watchlist and positions every 30 s and a scoped rule fires only for its symbols) Rule scope: symbol, **holdings**, watchlist (holdings needs portfolio sync).
- [ ] G-16 Declarative JSON rule form `{scope, condition, threshold, horizon, cooldown, severity}` (today a string DSL).
- [x] G-17 (done 2026-11-17, `d97b816`: rules indexed by tenant and metric) Rules indexed by trigger so cost scales with events, not tenants times events.
- [~] G-18 (audited 2026-11-24: every alert stores `causes` (ledger.alerts.causes), which holds the belief version that fired it; evidence and challenge ids are not included and the UI does not link them) Each alert carries `cause_event_ids` (belief version, evidence, challenge) and the UI links to them.
- [~] G-19 (2026-11-17, `0f9d28b`: the Sentinel pushes at most the plan's alerts per hour per workspace (free plan 20); extra alerts are still written to the ledger and listed, counted in sentinel_alerts_digested, and a counter outage never suppresses an alert. A daily digest message is not built) Per-tenant delivery rate limit and **digest fallback** (alert-fatigue controls), plus an optional daily digest.
- [x] G-20 (done 2026-11-17, `956be98`: GET/PUT/PATCH/DELETE /v1/alerts/rules and POST /v1/alerts/{id}/read; soft delete (migration 0028)) Notification centre API: `GET /v1/alerts`, `POST /v1/alerts/{id}/read`, **rule CRUD** (only `POST /alert-rules` exists; no list,
  update, delete, enable toggle).
- [ ] G-21 Email delivery (PRD F4 "optionally by email"). Free path: SMTP through a free-tier provider, or skip and record the deviation.
- [x] G-22 (done 2026-11-17, `d97b816`: alert.triggered published with tenant_id) `alert.triggered` event.
- [x] G-23 (done 2026-10-13, `f1a6ec2` (the page), confirmed 2026-11-24: AlertsPage.tsx builds the sentence ('Alert me when ... at most once per ...') and shows it above the save button) Rule-builder UI generating the sentence preview before saving (confirm `AlertsPage.tsx` does).

### G.3 Portfolio sync (`services/scouts/portfolio`, NOT BUILT)

- [ ] G-24 Scheduled and on-demand read-only sync of holdings and positions from the broker, stored encrypted in
  `trading.positions_snapshot` (bitemporal; the table does not exist).
- [ ] G-25 `portfolio.synced` event.
- [ ] G-26 `get_holdings()` tool with redaction by default.
- [ ] G-27 Portfolio-aware chat ("what changed in my holdings today?") with values redacted from LLM prompts unless needed (verified in
  gateway logs).
- [ ] G-28 Sync failures isolated per tenant and surfaced only to that tenant.
- [ ] G-29 Needs a live broker account (Gate A) or a mocked source for development. Note: Angel One portfolio endpoints are free; Kite
  holdings need the paid plan, so build against the provider-neutral interface.

### G.4 Phase 06 acceptance still open

- [ ] G-30 Killing a worker mid-analysis resumes without duplicate evidence (proven for the 3-stage version; re-prove after expansion).
- [~] G-31 (2026-11-17, `ca2342d`: the whole chain now exists and was run for real: Temporal server started by make up, worker managed by run_services, refresh_daily_bars step (retries about 4 hours for the broker's candle), EOD, proposals; schedule eod-daily with an 18 hour catch-up window, next run 2026-11-18 16:00 IST. Today's run through Temporal succeeded (350 bars, 150 beliefs, 0 failures). Not yet seen running unattended on consecutive days; the Mac must be awake at 16:00) EOD auto-runs after close on trading days and skips holidays (scheduled for 16:00 IST weekdays; verify it has run unattended
  on consecutive days).
- [ ] G-32 Rule "de-rating over 40 percent on any holding" fires once with cause links and respects cooldown (needs holdings).
- [ ] G-33 Alerts arrive in the browser in real time over WebSocket (built for the dev dashboard; the `frontend` AlertsPage uses polling,
  `refetchInterval: 15_000`).
- [ ] G-34 Budget exhaustion produces a labelled partial result.

---

## 10. Area H: Risk, OMS, paper trading (Phase 07)

Sources: `docs/PHASE-07-risk-oms-paper-trading.md`, `docs/TRD.md` §12, §13, `docs/ARCHITECTURE.md` §8, `docs/MULTI-TENANCY.md` §11.

### H.1 Built (single user)

Policy (long-only, sized from the 10 percent quantile), proposal creation, TradeProposalWorkflow, Risk Warden with 12 rules, OMS state
machine, SimBroker, positions and P&L, kill switch with re-auth and auto-trigger on daily loss, reconciliation framework, API, Trading page,
paper report, trading replay, slippage-versus-quotes report.

### H.2 Gaps

- [ ] H-01 `services/oms` as a service (today a library plus Temporal activities).
- [x] H-02 (done 2026-11-17, `315d2ac`: tenant_trading_enabled and platform_kill_switch added; the warden now has 14 rules) Risk Warden rules missing from TRD §12: **tenant trading enabled** and **platform kill switch off**. Implemented: max position
  value, gross exposure, sector exposure, daily loss, order rate, F&O ban, circuit proximity, liquidity, market status, price band,
  duplicate detection, belief consistency.
- [x] H-03 (done 2026-11-17, `315d2ac`: trading.policies (migration 0029, class T, forced RLS) holds per-tenant limits, validated: tighten only, never past the platform maximum; a tenant with no row cannot trade) Risk limits stored **per tenant** in `trading.policies` (table absent; limits currently come from settings or constants).
- [~] H-04 (done 2026-11-17, `315d2ac`: PUT /v1/tenant/trading, owners only, needs acknowledge_risk to enable, audited; a broker connection with order permission is not required yet because no live broker exists) Per-tenant trading enablement (off by default, enabled deliberately with risk-disclosure acknowledgement, connected broker with
  order permissions, own limits).
- [~] H-05 (done 2026-11-17, `315d2ac`: Redis platform switch read on every proposal job and every order submit, unreadable counts as halted, operated with backend/scripts/platform_killswitch (reason required, audited in the platform chain); there is no platform_admin login yet, so no HTTP admin route) **Platform kill switch** operable by `platform_admin`, halting all tenants, audited (PRD AC6.7).
- [~] H-06 (`315d2ac`; the tenant switch already worked per workspace through RLS; the platform switch is added above) Per-tenant kill switch (the current switch is single-user).
- [ ] H-07 `proposal.created`, `order.*`, `killswitch.toggled`, `approval.given`, `approval.rejected` events and topics.
- [ ] H-08 WebSocket `orders` channel (protocol defines the message; nothing feeds it).
- [ ] H-09 (audited 2026-11-24: the policy has a version (`policy-v1`, a code constant) but entry, exit and sizing rules are code, not a versioned data file) Policy as a **versioned file** with entry, exit and sizing rules and a replay-visible version (exists as code with a version;
  confirm it is data-driven config).
- [x] H-10 (done 2026-10-07, `757c07c`: unique index `one_live_proposal_per_key` on trading.proposals (proposal_key is symbol|side|horizon) for every state up to partially filled (migration 0019); confirmed 2026-11-24) Dedup rule: one active proposal per (symbol, side, horizon).
- [ ] H-11 Proposal approval timeout default decision (a `[DECISION]` in the doc).
- [~] H-12 (`315d2ac`; the platform switch and the tenant switch are both checked before an order is submitted) Kill switch must be checked before `submit_order` and before every retry (confirm in the workflow).
- [ ] H-13 Daily loss monitor on realised plus unrealised loss feeding an auto kill switch and an alert.
- [~] H-14 (2026-11-18, `fcbbfc4`: tested that an approved order submitted after the close, past the price band, or after the kill switch went on ends rejected or cancelled with no fill, that a second submit never sends twice, and that a second approval click is refused with 409 and signals once; the Risk Warden itself is not re-run at submit, so an F&O ban that starts during the wait is not caught by it, only by the broker simulation's own checks) Scenario tests: market close during approval wait, symbol enters the F&O ban list during the wait, circuit hit, stale quote,
  duplicate approval clicks.
- [ ] H-15 Crash and restart at any workflow step never duplicates or loses an order (live Temporal tests cover four cases; broaden).
- [ ] H-16 `GET /v1/portfolio` returns simulated positions only; connect to synced holdings.
- [ ] H-17 Paper-trading period of the defined length (decide the number; suggested 20 sessions) with daily reports and zero limit breaches (X-04).
- [ ] H-18 Weekly paper review and tuning only through versioned policy changes.
- [ ] H-19 Slippage model error recorded in the outcome log; the current report compares a 5.00 bps simulated median with a 188.73 bps
  realised daily range, which is not a like-for-like quote comparison. Replace with spread data once live quotes exist.
- [ ] H-20 Automatic (no-approval) mode: stays disabled; only design it if a separate ADR justifies it.
- [ ] H-21 Fill in the Phase 07 outcome log table (paper sessions completed, breaches, rejections by gate, slippage model error).

---

## 11. Area I: Live trading and launch (Phase 08)

Sources: `docs/PHASE-08-live-trading-and-launch.md`, `docs/compliance.md`, `docs/PRD.md` §14, `docs/MULTI-TENANCY.md` §11, §12.

### I.1 Gate A: live trading for the owner's own account

Built but **not connected to anything**: `LiveGuards`, `LiveBroker` (place, find-by-tag after ambiguous failure, cancel), `UpdateLedger`
(idempotent updates), `run_checklist`, `docs/compliance.md`, five runbooks. `LiveBroker` and `LiveGuards` are not imported by any
service, workflow or script (only tests).

- [ ] I-01 Real broker adapter implementing the full interface: `place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`,
  `get_positions`, `get_holdings`. Current `KiteLike` protocol has `place_order`, `orders`, `cancel_order` only; **no modify, no
  get_positions, no get_holdings**.
- [ ] I-02 Method names and parameters verified against current SDK documentation (`[VERIFY]`).
- [ ] I-03 Map OMS order types, validity and product types to broker equivalents, and **reject unsupported combinations before sending**.
- [ ] I-04 Client-side rate limiting.
- [ ] I-05 Error taxonomy: network error with unknown outcome, broker rejection, validation error, each mapped to a defined OMS transition;
  unclassified errors fail closed.
- [ ] I-06 Order tagging with the client order ID where the broker supports it (tag derivation exists; confirm against the broker's real field).
- [~] I-07 (`745238c`; ADR-0022 drafted, proposed; PHASE-08/TRD/README wording still to update) Broker choice: Kite Connect is paid (Rs 500 per month) and unaffordable per the memory file. **Decision needed**: build the live
  adapter against Angel One SmartAPI (free) and keep Kite as an optional adapter. Update PHASE-08, TRD and README accordingly.
- [ ] I-08 Order updates: subscribe by WebSocket or postback (mechanism to verify), fall back to polling; translate to OMS transitions;
  out-of-order and duplicate updates handled (ledger built); update-latency and gap monitoring; route to the right tenant; fail closed.
- [~] I-09 (2026-11-18, `281b8bf`: scripts/resolve_reconciliation shows a position mismatch and, only with --apply and a reason, makes the stored position match the fills and writes an audit entry; the broker-side comparison is still against stored state, not a live broker) Live reconciliation every N minutes and at close against the **broker's** orders and positions (today compared against stored
  ledger state only); soft kill, alert, `trading.reconciliations`, audited manual resolution.
- [ ] I-10 Detect and import **manual trades placed outside StockSense** as external positions so exposure checks stay correct.
- [ ] I-11 Environment guards: `live` requires an explicit flag, a separate credential set, a startup confirmation printing limits and target
  account, and passing compliance checks; `local` and `replay` **cannot** load live credentials (enforced by the settings layer).
- [x] I-12 Every trading surface shows `LIVE` or `PAPER`; the live approval dialog requires typing the symbol. Done 2026-11-18, `0175437`: `trading_mode` on `/system/status`, `ModeBadge` on the Trading page, `ApprovalConfirm` gates a live approval on the typed symbol (rejects never gated). Paper-only today, so LIVE is untested end to end.
- [ ] I-13 Staged go-live: L0 shadow mode (build requests, log them, send nothing, compare with SimBroker), L1 single minimum-size order, L2
  tiny sizes, L3 normal limits; stage gates and "any incident returns to the previous stage" written down in advance.
- [ ] I-14 Compliance register: every V8 requirement with source and implementation. Items A1, A2, A3 are Open or unverified;
  A10 (L1 order end to end) is Open; A11 broker-side reconciliation is Partly built; A12 runbooks not walked through.
- [ ] I-15 Startup compliance checks that refuse to start (for example an egress IP check).
- [~] I-16 (2026-11-18, `281b8bf`: the checklist now also checks the feed is connected (in session only), the platform kill switch is off and the trading policy is loaded, and lists backups as a warning that does not block a paper day; compliance guards and token validity are reported through the live guards and the feed) Pre-session checklist covers: token valid, feed connected, compliance guards passing, limits loaded, kill switch off,
  reconciliation clean, backups current. It currently fails closed on "yesterday's bar missing"; add the missing items.
- [ ] I-17 Duplicate-order fault test covering every failure mode (timeout before receipt, timeout after receipt before response, lost
  response, crash between submission and recording).
- [ ] I-18 Kill switch cancelling real open orders, tested at L1 or L2 with a far-from-market limit order.
- [ ] I-19 Monitoring for live: alerts on rejection spikes, order-update gaps, reconciliation mismatch, daily loss approaching limit,
  kill-switch toggles, compliance failures, token expiry approaching, `tenant_context_missing_total`, isolation-suite failure,
  authentication failure spikes.
- [ ] I-20 Re-verify V1, V2, V3 and V8 at the go-live date.
- [ ] I-21 Written go-live and rollback plans (B-21).
- [ ] I-22 Live risk limits set far below paper limits for the first stage.

### I.2 Gate B: multi-tenant launch

All of Area A, plus:

- [ ] I-23 V15 to V18 answered in writing and recorded in `docs/compliance.md` (X-05 to X-08).
- [ ] I-24 If registration is required and not held: platform feature flag disabling proposals, **research-only mode**, documented and
  visible in the UI.
- [ ] I-25 Backups with point-in-time recovery, documented RPO and RTO, object-store versioning and lifecycle rules, and a **timed restore
  drill** with the isolation suite passing on restored data (X-10).
- [ ] I-26 Document what is not recoverable and write an explicit decision on tenant data-key custody and backup.
- [ ] I-27 The full isolation suite passes against the **production configuration**.
- [ ] I-28 SLOs defined, measured and published internally (API availability in market hours, tick-to-screen p95, alert delivery latency,
  error budgets); a **status page** updating from monitoring.
- [ ] I-29 Incident process: severity definitions, who is called, communication template, post-mortem requirement.
- [ ] I-30 Support tooling and the admin surface (tenant list, suspend, quota override, support-session request, platform kill switch,
  dependency health) plus a tenant-metadata view with content redacted by default.
- [ ] I-31 Onboarding completing in under 60 seconds with no broker connection (NFR-16) with the empty states from UI-SPEC §13.
- [ ] I-32 Legal and policy surface: terms of service, privacy policy, risk disclosure shown before trading is enabled, grievance contact if
  V16 requires one. To be written with counsel.
- [ ] I-33 Per-tenant cost reconciled daily against provider invoices within a documented tolerance.
- [ ] I-34 Load test at the target tenant count meeting the fairness bound (NFR-15); multi-tenant soak for a full simulated session.
- [ ] I-35 V10 re-read (Redpanda BSL and TimescaleDB TSL resale restriction) against the product's shape.
- [ ] I-36 ADR-0020 accepted (deployment target).

---

## 12. Area J: Frontend

Sources: `docs/UI-SPEC.md`, `docs/PHASE-02` §6B.4, `docs/FOLDER-STRUCTURE.md` §7.

### J.1 What exists

React 19, Vite, React Query, React Router. Pages: Landing, Login, Dashboard, Stock, Chat, Alerts, Calibration, Trading, Settings (a
placeholder listing what each tab needs). Components: ScenarioBar, RangeBar, RegimeChip, AgeLabel, AppShell, EmptyState, ErrorState,
LoadingBlock, ModeBadge, ChatText, and the `ui` primitives Dialog, Drawer, Tabs, Toast and ApprovalConfirm plus the state components
StaleBadge, NoEdgeBadge, QuotaBanner, DisconnectedBanner and SuspendedPage (not yet placed in pages). A WebSocket client for the
dashboard quotes, generated API types (`types/generated.ts`, not yet used by the pages), hand-written `types/api.ts`, `tokens.css`,
a copy module and 10 test files.

### J.2 Missing pages and routes

- [ ] J-01 **Register** page (workspace name defaulted from email).
- [ ] J-02 **Onboarding** page (add symbols with "start with Nifty 50", optional broker connect, go to dashboard).
- [ ] J-03 **Settings** tabs: Workspace, Members, Broker, Trading (enablement and risk limits with platform maxima), Usage, Data (export and
  typed-confirmation deletion). All six are placeholders.
- [ ] J-04 **Admin** route (platform roles only).
- [ ] J-05 Separate **Proposals** and **Orders** pages (today both live on one `TradingPage`); order state history expanded with every transition.
- [ ] J-06 Route guards by role; tenant switcher in the top bar.

### J.3 Missing or partial components

- [ ] J-07 `Sparkline`, `QuantileTable`, `EvidenceRow`, `RiskCheckList` as standalone components (confirm which are inline in pages).
- [~] J-08 (2026-11-17, `4975236`: Dialog (labelled, focus-trapped, Escape, focus returns), Drawer, Tabs (arrow keys, Home, End) and Toast (polite) in frontend/src/components/ui with tests; Button, Input, Select, Textarea, Toggle, Table and Tooltip are plain elements still) Primitives: `Button`, `Input`, `Select`, `Textarea`, `Toggle`, `Dialog` (focus-trapped), **`Drawer`** (evidence detail with quoted span,
  raw document link, falsifier, cluster), `Table`, `Tabs`, `Tooltip`, `Toast`.
- [~] J-09 (2026-11-17, `4975236`: StaleBadge, NoEdgeBadge (reasons verbatim, not greyed), QuotaBanner, DisconnectedBanner and SuspendedPage added; not yet placed in the pages) State components: `StaleBadge`, `NoEdgeBadge`, `QuotaBanner`, a suspended-tenant page, a disconnected banner.
- [ ] J-10 Layout: `SideNav`, `TopBar`, `PageHeader` as separate components; top bar must show workspace, market status with IST time, feed
  status dot with label, and `PAPER`/`LIVE`; quota summary at the bottom of the nav.
- [ ] J-11 Evidence drawer on the stock page (the Evidence section exists; drawer not found).
- [ ] J-12 Stock page: deep-analysis button streaming stage progress inline with running cost, narrative with snapshot ID and age at the top
  (confirm; `sseFetch.ts` exists).

### J.4 Real-time behaviour (UI-SPEC §9)

All pages poll with React Query `refetchInterval`; **there is no WebSocket client in `frontend/`** (only the legacy dev dashboard has one).

- [x] J-13 (done 2026-11-17, `ab9f482`: frontend/src/api/socket.ts, one socket per tab, opened after the first snapshot; wired to the dashboard watchlist quotes only) `api/socket.ts`: one WebSocket per tab opened after the first snapshot, subscribing to visible symbols plus `alerts` and `orders`.
- [x] J-14 (done 2026-11-17, `ab9f482`: sequence gap and resync_required refetch the snapshot; reconnect with backoff and jitter capped at 30 s; subscribe carries last_seq) `seq` gap handling with `resync_required` triggering a full snapshot refetch; reconnect with backoff and jitter (cap 30 s) and `last_seq`.
- [x] J-15 (done 2026-11-17, `ab9f482`: updates go into the query cache) Apply updates to the query cache, never component state.
- [~] J-16 (`ab9f482`; done for the watchlist rows: channels follow the symbols on screen; rows scrolled out of view are not tracked) Subscribe only to on-screen rows; unsubscribe rows scrolled out of view.
- [x] J-17 (done 2026-11-17, `ab9f482`: closes after 60 s hidden, reopens and refetches on focus) Close the socket when the tab is hidden more than 60 s; reopen and refetch on focus.
- [~] J-18 (the 150 ms fade and reduced-motion rule already existed in base.css; verified present) 150 ms value fade (not flash colours) and `prefers-reduced-motion` support.

### J.5 Spec compliance

- [~] J-19 (2026-11-17, `1cf8e1f`: backend/scripts/export_ts_types writes frontend/src/types/generated.ts (39 types) from the OpenAPI schema and CI checks it is current; the pages still import the hand-written types/api.ts, so migrating them is open) **Generated API types** from OpenAPI (types are hand-written in `types/api.ts`, which the spec forbids).
- [ ] J-20 Keyboard shortcuts: `/` focuses symbol search, `g d` returns to the dashboard.
- [ ] J-21 Responsive behaviour at 1280, 1024, 768 and below 768 (dashboard becomes cards; chat becomes single pane with citation sheet;
  approval cards never abridged); usable at 200 percent zoom with no horizontal scroll.
- [ ] J-22 Accessibility: visible focus rings, text alternatives for `ScenarioBar`, `RangeBar` and `Sparkline`, `aria-live="polite"` for streaming chat
  announced once, focus-trapped labelled dialogs, real `<table>` markup with `<th scope>`.
- [x] J-23 Number and time formatting rules (Indian digit grouping, IST 24-hour, `—` for missing, sample size beside statistics).
  Done 2026-11-18, `1c35b15`: `lib/format.test.ts` pins every row of UI-SPEC §10; it found `formatMoney` dropping paise at or below ₹1,000, now fixed.
- [ ] J-24 All ten state renderings from UI-SPEC §8, including quota exceeded, suspended and disconnected.
- [x] J-25 Copy module covering every message in UI-SPEC §13. Done 2026-11-18, `e386b07`, `a85b385`: `src/copy.ts` (the existing module, which pages already use) now holds all 11 lines, with tests for the wording and the tone rules (`src/copy.test.ts`).
- [ ] J-26 Dashboard: Regime and Status columns, screener panels, "type `/`" interactions, mobile card mode.
- [ ] J-27 Dashboard and stock pages for horizons including the **nowcast** row.
- [~] J-28 (audited 2026-11-24: coverage table and, since `92e5a85`, source reliability and tempering; no reliability diagram and no breakdown by regime) Calibration page: reliability diagram SVG, coverage table, breakdown by regime and by source.
- [~] J-29 (audited 2026-11-24: 10 frontend test files, 61 tests (all pass): copy, format, apiClient, socket, ChatText, ui primitives, ApprovalConfirm, and the Dashboard, Stock and Chat pages; no route tests, and none for Alerts, Calibration, Trading or Settings) Component tests for every data component and route tests (one test file exists, `DashboardPage.test.tsx`).
- [ ] J-30 Retire or keep `tools/dev-dashboard` deliberately (the doc keeps it for feed debugging); move it to `frontend/dev-dashboard` or document its location.
- [ ] J-31 A decision on charting for the post-V1 enhancement pass (price history and calibration charts), per UI-SPEC §15.

---

## 13. Area K: API surface versus TRD §7.1

Existing routes (2026-11-24, all under `/v1`; the account and tenant routes are listed in K-01 and K-02): `POST /auth/login`, `GET /stocks/{symbol}`, `GET /stocks/{symbol}/evidence`, `POST /alert-rules`, `GET /alerts`,
`GET /screener`, `GET /system/status`, `POST /analysis`, `GET /analysis/{id}`, `GET /analysis/{id}/stream`, `POST /chat/sessions`,
`POST /chat/sessions/{id}/messages`, `GET /dashboard`, `GET|PUT /watchlist`, `GET /proposals`, `GET /proposals/{id}`,
`POST /proposals/{id}/approve|reject`, `GET /orders`, `GET /orders/{client_order_id}`, `GET /portfolio`, `GET|POST /killswitch`,
`GET /calibration`, plus `GET /reliability`, `GET /evidence/{id}`, `GET /stocks/{symbol}/forecasts`, `GET /screener/lists/{name}`, alert-rule CRUD under `/alerts/rules`, and `GET|PUT /tenant/trading`.

Missing from the spec:

- [x] K-01 (done 2026-11-17, `dca6ca0`: routes live: /auth/register, /auth/session, /auth/refresh, /auth/logout, /me, /me/tenants, /me/tenants/{id}/token) Account: `/auth/register`, `/auth/refresh`, `/auth/logout`, `/me`, `/me/tenants`, `POST /me/tenants`, `/me/tenants/{id}/token`.
- [~] K-02 (GET /v1/tenant/audit, /tenant/members, /tenant/broker-connections, POST /tenant/export and /tenant/delete exist; GET and PATCH /v1/tenant and /v1/tenant/usage do not) Tenant: `GET|PATCH /tenant`, `/tenant/members`, `/tenant/broker-connections`, `/tenant/usage`, `/tenant/audit`, `POST /tenant/export`,
  `POST /tenant/delete`.
- [x] K-03 (done 2026-11-17, `7cbef83`: GET /v1/evidence/{id} and GET /v1/stocks/{symbol}/forecasts) `GET /evidence/{id}`, `GET /stocks/{symbol}/forecasts`.
- [ ] K-04 `POST /analysis/{symbol}` and `GET /analysis/runs/{run_id}` and `/stream` in the documented shape.
- [x] K-05 (done 2026-11-17, `956be98`: see G-20) `GET|POST|PUT|DELETE /alerts/rules` (full CRUD), `POST /alerts/{id}/read`.
- [ ] K-06 Platform: `/admin/v1/tenants`, suspend, unsuspend, quota override, support sessions, `killswitch/platform`, `health/detail`.
- [~] K-07 (audited 2026-11-24: the analysis stream emits `stage`, `done` and `error`; the chat stream emits `route`, `token`, `quota` and `done` but no `stage` or `error`) SSE event types `stage`, `quota` and `error` across chat and analysis streams (confirm).
- [ ] K-08 WebSocket: `subscribe {channels, last_seq}`, `unsubscribe`, `ping`; server messages `belief`, `screener`, `order`, `quota`.
  `quote`, `status`, `resync_required` and `alert` are the only ones with producers.
- [~] K-09 (audited 2026-11-24: Idempotency-Key and RFC 7807 are done (A-74, A-75); ETag is not; cursor pagination exists only on GET /v1/tenant/audit) `Idempotency-Key`, ETag, cursor pagination, RFC 7807 (see A-74, A-75).
- [x] K-10 (done 2026-11-17, `dca6ca0`, same script) Generate OpenAPI and commit `docs/API.md` (B-23).

---

## 14. Area L: Events, topics and schemas

Schemas that exist: sample, config.changed, drift.detected, forecast.issued and resolved, market ticks, bars (1s, 1m, 1d), signals, gap,
view.subscriptions.

- [~] L-01 (`3ee09d5`, `fb89a67`, `d97b816`; evidence.created, challenge.raised, reliability.updated and belief.updated done 2026-11-17; the other topics in the list are still open) Missing payload schemas and topics (all in `topics.yaml` terms): `evidence.created`, `challenge.raised`, `belief.updated`,
  `reliability.updated`, `model.output`, `calibration.report`, `screener.updated`, `news.raw`, `filings.raw`, `flows.raw`, `corp.actions`
  (corporate actions are written to a table but not published), `alert.triggered`, `alert_rule.changed`, `analysis.requested`,
  `proposal.created`, `approval.given`, `approval.rejected`, `order.*`, `killswitch.toggled`, `watchlist.changed`, `portfolio.synced`,
  `quota.exceeded`, `tenant.*`, `member.changed`, `broker.connected`, `broker.disconnected`, `support_session.*`.
- [x] L-02 (done 2026-11-17, `f2da39d`: payloads declare TENANT_SCOPED; a test over every registered payload requires a required tenant_id on workspace events and none on shared ones; the consumer sends a workspace event without a tenant to the dead-letter queue. Only alert.triggered is a workspace event so far) `tenant_id` in the envelope for class T events and consumer rejection when absent.
- [x] L-03 (done 2026-11-24, `121e2e3`: docs/EVENT-CATALOGUE.md is generated from topics.yaml and the payload registry, checked in CI, and shows no topic without a payload or payload without a topic) Event catalogue document listing every event, class and retention.
- [ ] L-04 Retention and partitioning per TRD §6.3 (per-topic retention is set in `topics.yaml`; confirm values match the table).
- [ ] L-05 Dual-publish procedure for breaking schema changes (documented; no tooling).

---

## 15. Area M: Data model versus TRD §8

| TRD table | State (audited 2026-11-24 against migrations 0001 to 0032) |
|---|---|
| `platform.*` (tenants, users, plans, audit_log, usage_llm, usage_metered, support_sessions, incidents) | Built (migration 0021; users moved in 0025). Nothing writes `usage_llm` or `incidents` yet |
| `tenant.*` (members, sessions, broker_connections, data_keys, quota_overrides) | Built (migration 0021), forced RLS |
| `app.watchlists` | Built with `tenant_id` (0022); `app.watchlist_items` is not a separate table (watchlist storage form to confirm) |
| `app.alert_rules` | Built with `tenant_id` (0022); soft delete (0028) and scope (0032) |
| `app.notifications` | Built as `ledger.alerts` with `tenant_id`; kept in `ledger` (A-16) |
| `app.conversations`, `app.messages` | Built as `ledger.conversations`, `ledger.messages` with `tenant_id`; kept in `ledger` (A-16) |
| `app.settings` | Built with `tenant_id` |
| `app.analysis_runs` | Built as `ledger.analysis_reports` with `tenant_id` |
| `trading.policies` | Built (0029, class T, forced RLS) |
| `trading.proposals`, `orders`, `order_transitions`, `fills` | Built with `tenant_id` (0022) |
| `trading.positions_snapshot` | NOT BUILT (`trading.positions` exists) |
| `trading.reconciliations` | Built |
| `trading.killswitch_log` | Built as `trading.killswitch_audit`; the switch itself is per tenant, plus a Redis platform switch |
| `ledger.evidence`, `belief_versions`, `forecasts`, `lr_tables`, `snapshots`, `config_versions`, `events` | Built (`evidence` lacks several TRD columns: E-11) |
| `ledger.forecast_resolutions` | Merged into `ledger.forecasts` |
| `ledger.challenges` | Built (0027); the end-of-day job still stores its challenges as JSON on the belief (E-10) |
| `ledger.reliability_weights` | Built as `ledger.reliability` (no `weight_sd`: E-12) |
| `ledger.priors` | NOT BUILT |
| `projection.*` (4 tables) | 2 of 4 built (0027): `belief_state_current`, `evidence_active`. `screener_lists` and `calibration_current` are not |
| `docs.documents`, `docs.document_chunks` | Built |
| `market.*` (bars, features, corp_actions, instruments, universes) | Built; `universes` lives in `app.universes` |

- [ ] M-01 Bring the physical layout in line with TRD §8.1, or edit TRD §8.1 to match the deliberate deviations. Pick one and record it.
- [~] M-02 (done 2026-11-17, `06f1ad1` (migration 0031): bars_1s compressed after 1 day and dropped after 7 (one session made 116 MB); bars_1m and features compressed after 14 days and kept forever; tested that a duplicate and a late bar still write into a compressed chunk. features_1m and features_1d compression not added) Compression and retention policies for hypertables (a `[DECISION]` in TRD §8.4).
- [~] M-03 (2026-11-24, `ab7769e`: the migration runner now creates the monthly partitions of `ledger.events` 24 months ahead on every run; checked on the real database, 2 became 27. Still open: `app.messages` and `platform.audit_log` are not partitioned) (audited 2026-11-24: `ledger.events` is partitioned by month (migration 0002) but only the migration month and the next are created and nothing calls `ledger.ensure_events_partition` later, so an insert in a later month would fail (only the sample service writes to it today); `app.messages` and `platform.audit_log` are not partitioned) `ledger.events` partitioned by month; `app.messages` and `platform.audit_log` partitioned by month at tier C.
- [~] M-04 (audited 2026-11-24: every index on a class T table leads with tenant_id (A-19, tested); the pgvector index is still an ivfflat cosine index chosen without V11) Indexes: class T indexes leading with `tenant_id`; pgvector index verified (V11).
- [x] M-05 (done 2026-11-24, `b115a01`: docs/REDIS-KEYS.md. Of the 14 TRD keys 6 exist as documented, 2 differ (screener, platform kill switch) and 6 do not exist; the TRD table needs correcting) Redis key catalogue (TRD §8.5): confirm each documented key exists and class T keys are tenant-prefixed.

---

## 16. Area N: Observability

Defined metrics found: `bars_emitted_total`, `ticks_ingested_total`, and five `calibration_*` gauges. Health, readiness and metrics endpoints
exist per service. Dashboards that exist: `calibration`, `platform`, `realtime-latency`.

- [~] N-01 (2026-11-17, `38252de`, `3ee09d5`: added ws_connections, no_edge_ratio, orders_total{state}, evidence_rejected_total, event_to_belief_seconds, belief_updates_total, sentinel_alerts_fired_total and sentinel_alerts_digested_total on top of the LLM, risk and challenge metrics; still open: tick_to_screen, consumer_lag, ws_conflated_drops, coverage_80 by regime, quota_rejections, active_tenants, tenant_context_missing) Metrics from TRD §17 not found: `tick_to_screen_seconds` (histogram; the latency dashboard exists, confirm its metric),
  `event_to_belief_seconds`, `consumer_lag{group,topic}`, `ws_connections`, `ws_conflated_drops_total`, `belief_updates_total`,
  `no_edge_ratio`, `llm_tokens_total{task}`, `llm_cost_total`, `llm_latency_seconds`, `evidence_rejected_total{reason}`,
  `challenges_total{check}`, `orders_total{state}`, `risk_rejections_total{rule}`, `coverage_80{horizon,regime}`,
  `quota_rejections_total{dimension}`, `active_tenants`, `tenant_context_missing_total`.
- [ ] N-02 Grafana dashboards: `agents-llm`, `trading`, `tenants-quotas`, `platform-cost`.
- [~] N-03 (done 2026-11-17, `dca6ca0` for LLM, risk, calibration and tick-to-push; guarded by `tests/unit/test_alert_rules.py`; not run through promtool; remaining alerts wait on their metrics) Prometheus alert rules (none found): feed down, consumer lag, coverage breach, LLM budget at 80 and 100 percent,
  reconciliation mismatch, kill-switch toggled, `tenant_context_missing_total` above zero, isolation-suite failure, authentication failure
  spike, per-tenant quota rejection spike.
- [ ] N-04 Tracing context propagated through event headers end to end (tick to screen, news to belief); verify traces actually reach a
  backend; the OTel collector and Prometheus are only a profile.
- [~] N-05 (2026-11-18, `70e6211`: tests/unit/test_no_secrets_in_logs.py scans every logging call in the backend for names that look like credentials and finds none. `packages/observability` can bind correlation_id, symbol and snapshot_id to log lines (tested), but no service calls it yet, and there is no runtime log-scan) Structured logs with `correlation_id`, `symbol`, `snapshot_id` (and `tenant_id` as a log field, never a metric label) and a
  log-scan test proving no secrets or whole request bodies are logged.
- [ ] N-06 Application services are not in compose, so Prometheus has nothing to scrape in a default `make up` (the 2026-10-13 note
  acknowledges this).
- [ ] N-07 Clock-skew monitoring (NTP) per the failure-mode table.

---

## 17. Area O: Testing strategy (TRD §16)

Existing (2026-11-24): 1101 backend tests pass with none skipped, and 61 frontend tests in 10 files. Package and service unit tests, nine
integration test files against a real Postgres, Redis and object store, a replay determinism test for the sample service, lint-style
tests (no direct clock calls, tenant call convention, security boundaries, no secrets in logs, determinism in the belief paths),
Temporal integration tests for durability and the trade workflow.

- [~] O-01 (audited 2026-11-24: `backend/tests/integration/` holds 9 files (tenancy schema, runtime roles, audit log, tenant service, gateway accounts, repositories, belief engine outputs, bars) that run against the local Postgres, Redis and object store, not testcontainers; nothing yet runs services against Redpanda) `backend/tests/integration/` is empty: services against real Redpanda, Postgres and Redis via testcontainers.
- [ ] O-02 `backend/tests/property/` is empty at the cross-service level (package-level Hypothesis tests exist for bars, state machine).
- [ ] O-03 `backend/tests/fault/` is empty: kill services mid-workflow, drop broker connections, flush Redis, lose tenant context.
- [ ] O-04 `backend/tests/load/` is empty: tick throughput per tier, WebSocket fan-out, many-tenant fairness (locust or k6).
- [ ] O-05 `backend/tests/replay/`: only the sample service. Needed: a recorded week replaying to identical belief and forecast outputs;
  calibration regression.
- [~] O-06 (audited 2026-11-24: `tests/security/` and `tests/isolation/` do not exist; the same tests live in tests/integration and tests/unit (test_security_boundaries.py, test_tenant_call_convention.py) and the CI job `isolation` runs them) `backend/tests/security/` and `isolation/` do not exist (A.10).
- [ ] O-07 Contract tests for API schema (event schema compatibility exists in CI).
- [~] O-08 (audited 2026-11-24: `scripts/run_llm_eval` and the labelled sets exist (F-44 to F-47); not a CI gate) LLM eval tests (F.9).
- [x] O-09 (done 2026-11-17, `dca6ca0`: fail_under = 85 in backend/pyproject.toml, current 90%, proven to fail at 99) Coverage thresholds: `pytest --cov` runs, but no threshold gate is enforced in CI.
- [x] O-10 (done 2026-11-17, `dca6ca0`: static badge removed instead of generated; the CI badge shows pass or fail) Replace the README test-count badge with a generated value.

---

## 18. Area P: Documentation, ADRs and the verification register

- [x] P-01 (refreshed again 2026-11-24, `6643fab`: the status block was rewritten from the audited register and a browser check of the running stack; keep it in step when a phase changes) (committed `dca6ca0` 2026-11-17, but stale again on 2026-11-24: README.md still says 20 migrations (0001 to 0020) and 778 passed and 7 skipped; the repo has 32 migrations and the backend suite passed 1101 tests with no skips (frontend 61)) README (R-01) — done 2026-11-16 (uncommitted); verified against code: 20 migrations, 778 passed / 7 skipped, PydanticAI and LiteLLM not used, sklearn GBM, Temporal in use: status table, phase badge, "phases 04 to 08 not started", `llm_client is empty`, MinIO versus SeaweedFS,
  test count, runtime service table (omits auditor, workflows, news scout), and the repository layout section must match the repo.
- [~] P-02 (2026-11-18, `09d0f5e`: Phase 02, 04, 05 and 06 outcome logs now carry real measurements in dated follow-up sections; Phase 07 and 08 wait on the paper period and a live account) Phase docs' outcome-log tables (Phase 04, 05, 06, 07, 08) are blank; fill from real measurements as they become available.
- [ ] P-03 Phase 01 Part B and Phase 02 Part B acceptance checkboxes remain all unchecked: they are correct, but link each to the tasks above.
- [x] P-04 (done 2026-11-16, `745238c`) FOLDER-STRUCTURE state table is dated 2026-10-06 and says `llm_client` is empty and `belief_engine`, `auditor`, `sentinel`,
  `oms` are planned; update to reflect library-versus-service reality.
- [x] P-05 (done 2026-11-16, `745238c`: ADRs 0013 to 0022 written as proposed; acceptance is the owner's) ADRs 0013 to 0020 unwritten (A-01 to A-08), ADR for skipping Dagster (D-03), ADR for the Kite versus Angel One order path (I-07).
- [ ] P-06 Verification register: V9, V11, V13 not researched; V12 partial; V15 to V18 and V19, V20 not started; V8 initial pass only;
  V5 and V7 re-opened by V17; V10 to re-check. Assign a named owner to each (Phase 00's last checkbox is still open).
- [ ] P-07 Research notes list `[VERIFY]` items that need a dated "verified on" line once checked.
- [ ] P-08 `docs/compliance.md` Gate B rows B1 to B7 all Blocked or Open.
- [x] P-09 (done 2026-11-16, `745238c`) Document the hybrid state honestly in `ARCHITECTURE.md`: a "current implementation versus target" section so the doc is not
  read as a description of the code.
- [~] P-10 (2026-11-24, `f2ad74a`: the pre-session checklist now warns 60 days before the bundled calendar ends (2026-12-31) and refuses to start a day once it has ended. The 2027 holidays themselves are still to be transcribed from NSE's circular; they are not guessed) Annual task: transcribe the next year's NSE holiday calendar into `packages/config` before January (the bundled list covers 2025
  and 2026; 2027 is missing; entries from aggregators are marked "secondary" until checked against NSE's circular).

---

## 19. Area Q: Smaller items noticed in the code and docs

- [x] Q-01 (done 2026-11-16, `956a9d2`: removed `backend/workflows/.gitkeep`; the `pipelines/` and `tests/*` keepfiles stay because those directories are intentionally empty) `backend/pipelines/` and `backend/workflows/` contain `.gitkeep` files alongside real content in `workflows/`; remove stale keepfiles.
- [x] Q-02 (done 2026-11-18, `e56a6bc`: it held one file, an older draft of docs/PRD.md that nothing referenced; removed (recoverable from git history)) `Claude outputs/` directory in the repo root is not mentioned in any doc; decide whether it belongs in version control.
- [x] Q-03 (done 2026-11-18, `e56a6bc`: backend/replay/reports/README.md sets the rule: keep everything except daily live reports older than 60 days) `backend/replay/reports/*.md` are checked in; decide a retention policy.
- [x] Q-04 (done 2026-11-17, `dca6ca0`: the dev defaults still exist in code but Settings refuses them, and secrets under 32 characters, outside `local` (A-32)) Dev-only default secrets in settings (A-32).
- [x] Q-05 (done 2026-11-17, `dca6ca0`) `DEFAULT_USER_ID` sentinel appears in the gateway docstring; remove with tenancy.
- [ ] Q-06 `services/sample` is a convention reference; keep it updated as conventions change.
- [ ] Q-07 Universe tier is T2 (Nifty 50) per ADR-0009; T3 (Nifty 500) requires multiple feed connections, stream-engine partitioning,
  an incremental screener and an LLM priority queue.
- [x] Q-08 (confirmed 2026-11-18 and again 2026-11-24, no code change so no commit: the horizons are fixed at 1, 5 and 20 sessions and k at 1.0 in code; making them configurable per horizon would change every stored belief, so it stays a V1 decision, not a setting) Seven horizons and scenario `k` configurable per horizon: confirm config exposes them.
- [ ] Q-09 NSE holiday calendar secondary entries need primary verification.
- [ ] Q-10 `uv` workspace: three majors deliberately deferred in dependency upgrades (`mlflow-skinny` 2 to 3, `pandas` 2 to 3, `protobuf` 6 to 7,
  `cachetools`, `importlib-metadata`). Schedule a validated upgrade.
- [ ] Q-11 `hmmlearn` and `properscoring` flagged low-velocity (V12): choose maintained alternatives or vendor the maths.
- [ ] Q-12 Backlog candidates named in Phase 08 §15 (after launch): enhanced frontend pass, more evidence sources, universe upgrade, options data as
  evidence, native mobile client, physical isolation for a tenant that needs it, multi-member workspace features.
- [ ] Q-13 Two things the docs say must **not** be built without their own ADR: automatic no-approval execution, and any cross-tenant aggregate.

Found and handled in the 2026-11-24 health check (branch `fix/no-edge-when-evidence-ignored`). Everything here is done except Q-19, which needs a decision.

- [x] Q-14 (done 2026-11-24, `17eb69c`) A belief's version did not include its no-edge outcome, so a belief written while data was stale kept its ledger row (one row per version) after the data was fresh, and the screener, which reads the ledger, stayed empty. The outcome is now part of the version.
- [x] Q-15 (done 2026-11-24, `9be7f0f`) A fitted tempering tau of 0 (5 and 20 sessions since July 2026) made every symbol's belief the same base rate, and the screener listed them all as calls. Such a horizon is now marked no edge. This is the same weakness as E-36 and E-37; the cure is better evidence, not a different threshold.
- [x] Q-16 (done 2026-11-24, `9da08be`, `99fcfa5`) Dashboard fixed to the 5-day horizon with a message saying no beliefs existed. It now opens on 1 day, has a 1d / 5d / 20d switcher, and says when every belief is no edge.
- [x] Q-17 (done 2026-11-24, `7d2e54e`, `2039f23`) The daily end-of-day run uses the day its activity executes. After a delay it landed on a holiday and skipped the bar refresh, so missed sessions were never healed. An undated (scheduled) run on a closed day now runs the look-back refresh too; a run for an explicit date stays a clean no-op with no broker login. Starting the run with the schedule's own date is still better (see Q-19).
- [x] Q-18 (done 2026-11-24, `af0b59f`) `run_services start` stopped at the first failure, and tick_ingest (which logs in to the broker) starts first, so a broker outage took the whole stack down. tick_ingest is now optional: reported as degraded, the rest starts, and a later `start` retries it.
- [ ] Q-19 Start `EodWorkflow` with the scheduled date instead of `None`, so a delayed run forecasts the day it was scheduled for. Needs a decision on how a catch-up run labels its forecasts (`origin`, `known_time`).
- [x] Q-22 (done 2026-11-24, `9d6aae7`) The chat answer check treated the markers of a numbered list ("1. 2. 3.") as unsupported figures and threw good model answers away for the plain template. A marker is ignored only when it continues a list or starts one at 1, so an invented number cannot hide there.
- [x] Q-23 (done 2026-11-24, `31d7ba8`, `0557c2c`) The chat page showed raw markdown and citation markers, left an empty bubble above an error, lost focus after each answer, never showed the chat quota the gateway sends, and did not say why the plain template was shown. All fixed, with tests, and checked in the browser.
- [x] Q-24 (done 2026-11-24, `60ee3cc`, `dc3a6d7`) A chat answer attributed the model's own re-rating and de-rating probabilities to "analysts upgrading and downgrading". The numbers were right, so the number check could not see it. The prompt now says what the probabilities are, an answer that brings in analysts, upgrades, downgrades or brokerages is rejected unless a fact uses the word, and the screener facts include the range-bound share so the model need not work out a remainder.
- [x] Q-25 (done 2026-11-24, `e1cb002`) A rejected model answer is now logged with the problems found and its text, so a recurring rejection can be diagnosed.
- [x] Q-20 (done 2026-11-24, `75f6887`) tick_ingest exited when the broker login failed at startup. It now stays up in health-only mode (healthz ok, readyz unhealthy, feed reported down) and reconnects in the background with a back-off from 30 seconds to 15 minutes. Verified by pointing it at a dead broker address. Missing or rejected credentials still stop retrying.
- [x] Q-21 (done 2026-11-24, `8477d78`, `6013579`, `9e93aa7`) The stock page's evidence table has a Time column (the evidence response gained an optional `known_time`), and chat says "1 session", not "1 sessions".

---

## 20. Suggested build order (dependency-ordered, free-first)

The docs say phases must not be skipped. Because the code is ahead of the docs in some areas and far behind in others, this order resolves the
actual dependencies rather than the nominal phase numbers.

### Stage 1: unblock the real-time path (no new features, needs a market session)

1. X-01: get a live tick through Angel One. Record sessions daily (X-02). Everything real-time depends on this.
2. C-01 to C-10: verify latency, status, minute-bar comparison, dynamic subscription, replay of a recording.
3. Fix the README and phase-doc status (R-01 / P-01) so the plan reflects reality.

### Stage 2: make the batch product trustworthy

4. D-07, E-36, E-37: improve forecast and belief quality (the central product risk). Add informative evidence before more plumbing.
5. E-25, E-26 (regime-conditioned LRs and priors), E-30 to E-35 (reliability and tempering), E-38 to E-40 (property and adversarial tests).
6. Configure a free LLM (X-03, Groq free tier) and measure: F-44 to F-47 (eval set and first report).

### Stage 3: convert the batch job into the event-driven design

Status 2026-11-24: the belief engine, decay tick, rebuild, determinism lint, ranking service, Sentinel and `packages/tools` exist (E-01 to E-07, E-43 to E-46, G-13, F-36); `packages/tools` is not wired, and ChatTurn, Replay, the missing DeepAnalysis stages, task queues and the remaining analysts and scouts are open.

7. L-01 topics and schemas, then E-01 belief engine service, E-04 decay tick, E-05 rebuild, E-07 determinism lint, E-43 ranking service.
8. G-13 Sentinel as a consumer; G-01 ChatTurnWorkflow; G-03 full DeepAnalysis stages; G-02 ReplayWorkflow; G-05 task queues.
9. F-36 `packages/tools`; F-18 to F-20 analysts; F-24 to F-28 remaining Skeptic checks; F-12 to F-16 scouts, embeddings and clustering.

### Stage 4: multi-tenancy (do before adding more tables, per the doc's own warning)

Status 2026-11-24: steps 10 to 12 are mostly done (section 3 lists what is left); step 13 is partly done (H-02 to H-06).

10. A-01 to A-09 ADRs, then A-17 migration lint, A-10 to A-20 migrations and roles, A-21 to A-27 `packages/tenancy`, A-28 to A-32 `packages/security`.
11. A-33 to A-41 tenant service, A-42 to A-48 quotas and usage, A-49 to A-52 audit log.
12. A-62 to A-70 isolation suite as a blocking CI job; A-71 to A-77 gateway changes; C-11 to C-19 tenant-aware feed.
13. H-02 to H-06 per-tenant trading limits, enablement and kill switches.

### Stage 5: frontend completion

14. J-13 to J-18 WebSocket client, J-19 generated types, J-01 to J-03 Register, Onboarding and Settings tabs, J-08 primitives and Drawer, J-04 Admin.
15. J-20 to J-29 spec compliance, accessibility and tests.

### Stage 6: paper trading proof

16. H-17 run the paper period once beliefs can clear the policy (X-04). Fill outcome logs (P-02).

### Stage 7: Gate A, live trading for the owner

17. I-01 to I-22 with the free broker path (I-07), L0 to L3 staging, runbooks walked through (B-19, B-20).

### Stage 8: Gate B, only if serving others

18. X-05 to X-08, X-10 answered first, then I-23 to I-36 and the ops items in B-18 to B-25.

---

## 21. Counting

Counted on 2026-11-24 from the checkbox on each line of sections 3 to 19 (`[x]` done, `[~]` partly done, `[ ]` open), so the rows add up: done + partly done + open = items.

| Area | Items | Done | Partly done | Open |
|---|---:|---:|---:|---:|
| Blockers (X), section 2, not re-audited | 17 | 2 | 1 | 14 |
| A Multi-tenancy and security | 77 | 35 | 33 | 9 |
| B Platform and repository | 25 | 8 | 4 | 13 |
| C Real-time data | 29 | 6 | 8 | 15 |
| D Uncertainty core | 15 | 1 | 3 | 11 |
| E Belief layer | 49 | 18 | 13 | 18 |
| F Agents, LLM, chat | 52 | 6 | 14 | 32 |
| G Workflows, alerts, deep analysis | 34 | 6 | 5 | 23 |
| H Risk, OMS, paper trading | 21 | 3 | 5 | 13 |
| I Live trading and launch | 36 | 1 | 3 | 32 |
| J Frontend | 31 | 6 | 7 | 18 |
| K API surface | 10 | 4 | 3 | 3 |
| L Events | 5 | 1 | 1 | 3 |
| M Data model | 5 | 0 | 3 | 2 |
| N Observability | 7 | 0 | 3 | 4 |
| O Testing | 10 | 2 | 3 | 5 |
| P Documentation | 10 | 3 | 2 | 5 |
| Q Misc | 25 | 17 | 0 | 8 |
| **Total, sections 3 to 19** | **441** | **117** | **110** | **214** |

Blockers (X) are not checkboxes. X-01 and X-03 are resolved, X-02 is partly resolved (2 of 5 sessions), and the other 14 are open.

Each line is one checkable unit of work or one decision, not one commit. Several (for example A-25 or G-03) will take multiple sessions.

---

## 22. Maintenance of this file

When an item is finished, tick it and add the commit hash and the date next to it. When a doc is corrected (R-01 and related), delete the
matching line here. Re-run the audit after Stage 3 and Stage 4, because the structure of the code will have changed enough that the
"BUILT" claims in sections E, F, G and H need re-checking against the new services.
