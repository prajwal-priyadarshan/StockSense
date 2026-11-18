# Phase 06 — Alerts and Deep Analysis

| Field | Value |
|---|---|
| Depends on | Phase 05 |
| Unlocks | Phase 07 |
| Release | R2 — Finance bot |
| Demo at end | You define alert rules; when a belief shifts materially, an in-app alert appears in real time with its cause; opening a stock triggers a durable deep analysis that streams its stages into the page; killing a worker mid-run does not lose progress; the EOD process runs as a durable workflow |

---

## 1. Goal

Make StockSense proactive and robust: the Sentinel and notification centre, Temporal-based durable
workflows for deep analysis, chat turns and end-of-day processing, and portfolio sync.

## 2. Why this phase exists

A finance bot that only answers when asked misses the moments that matter. Durable workflows are
also the foundation the trading phase depends on (proposals that wait for approval).

## 3. Prerequisites

- [ ] Phase 05 acceptance criteria met.
- [ ] V9 verified (Temporal Python SDK: signals, timers, workflow versioning, activity retries).

## 4. Scope

**In scope**
- Temporal workers; workflows: `DeepAnalysisWorkflow`, `ChatTurnWorkflow`, `EodWorkflow`,
  `ReplayWorkflow`.
- Progress events → SSE for deep analysis.
- Deep-analysis caching with snapshot and age.
- Sentinel with rule DSL, dedup, cooldowns, severities.
- Notification centre (API + WS channel).
- Portfolio sync (read-only holdings/positions from Kite) and portfolio-aware chat context.
- Fast-refresh hooks for stale beliefs in chat.

**Out of scope**
- Trade proposals and execution (Phase 07).

## 5. Architecture slice

Durable workflows (§4.3), Sentinel (§4.5), flows 5.5 and 5.7, F4/F5/F8 in the PRD.

## 6. Step-by-step instructions

### 6.1 Temporal setup
1. Workers per task queue: `analysis`, `chat`, `eod`, `replay` (separate queues so heavy jobs
   don't starve chat).
2. Workflow code deterministic (Temporal's own requirement); all I/O in activities; activities
   idempotent with retry policies and timeouts.
3. Workflow versioning strategy documented (how to change workflows with runs in flight).
4. Clock integration: workflows use Temporal's time APIs in workflow code; activities use the
   StockSense Clock; replay mode uses `ReplayClock` in activities.

### 6.2 DeepAnalysisWorkflow
Stages (each an activity emitting a `progress` event):
1. `pin_snapshot` → snapshot ID.
2. `refresh_inputs` → ensure latest bars, documents, flows (bounded time).
3. `run_analysts` (parallel): technical, fundamental, event (recent unprocessed docs), regime.
4. `skeptic_review` → code checks + LLM critique.
5. `update_beliefs` → wait for Belief engine to process the run's evidence (by correlation ID)
   or read the resulting belief version.
6. `narrate` → stock-page summary with citations.
7. `cache_result` → store result keyed by (symbol, snapshot) with TTL/staleness policy.
Budget enforced per run; if exhausted mid-run, finish with partial result clearly labelled.

### 6.3 ChatTurnWorkflow
Move Phase 05's in-process chat orchestration into a workflow: pin snapshot → context → tools →
(optional) fast refresh when beliefs are stale → Narrator → stream tokens via activity heartbeat
or a side channel (Redis stream per turn) consumed by the gateway's SSE handler.

### 6.4 EodWorkflow
Ordered activities: finalise bars → EOD features → EOD models → evidence refresh (code sources +
fundamentals) → belief recomputation → issue forecasts → Auditor resolutions → reliability and
tempering updates → drift checks → calibration report → retraining trigger (Dagster) if drift.
Scheduled via Temporal schedules after market close (trading-calendar aware).

### 6.5 ReplayWorkflow
Wraps the replay harness: create isolated namespace → player → wait for consumers to drain →
comparator/calibration report → teardown (optional).

### 6.6 Sentinel
1. Rule DSL (TRD §5.9), examples:
   - `belief_prob_above`: scenario, threshold, horizon, scope (symbol/holdings/watchlist)
   - `belief_shift`: scenario, delta percentage points, window
   - `regime_change`: scope (index/symbol), to_state
   - `evidence_severity`: event_type(s), min severity, scope
   - `no_edge_change`: scope
   - `feed_status`: states (system alerts)
2. Evaluation on relevant events; dedup key (rule, symbol, window); cooldown; severity.
3. Persist to `app.notifications`; publish to `alerts:{user}`; `alert.triggered` event.
4. Each alert carries `cause_event_ids` (belief version, evidence, challenge).

### 6.7 Notification centre
- API: `GET /v1/alerts`, `POST /v1/alerts/{id}/read`, rules CRUD.
- WS channel `alerts`.
- Dev page: notification list with links to the causing belief change.

### 6.8 Portfolio sync
1. Scheduled read-only sync of holdings/positions from Kite; store encrypted in
   `trading.positions_snapshot` (bitemporal).
2. Tools: `get_holdings()` (redacted quantities by default, full when question requires).
3. Sentinel scope `holdings` uses the latest snapshot.

### 6.9 Deep-analysis API
- `POST /v1/analysis/{symbol}` → `run_id` (returns cached result immediately if fresh).
- `GET /v1/analysis/runs/{run_id}` and SSE `/stream` with `stage` events.

## 7. File structure added in this phase

```
workflows/
├── worker_main.py
├── task_queues.py
├── deep_analysis/
│   ├── workflow.py
│   └── activities.py
├── chat_turn/
│   ├── workflow.py
│   └── activities.py
├── eod/
│   ├── workflow.py
│   ├── activities.py
│   └── schedule.py
├── replay/
│   ├── workflow.py
│   └── activities.py
└── common/
    ├── progress.py
    ├── snapshot.py
    ├── budgets.py
    └── retry_policies.py
services/
├── sentinel/
│   ├── main.py
│   ├── dsl.py
│   ├── evaluators/
│   │   ├── belief_prob_above.py
│   │   ├── belief_shift.py
│   │   ├── regime_change.py
│   │   ├── evidence_severity.py
│   │   ├── no_edge_change.py
│   │   └── feed_status.py
│   ├── dedup.py
│   └── Dockerfile
├── scouts/portfolio/
│   ├── main.py
│   └── sync.py
└── gateway/routers/
    ├── analysis.py
    └── alerts.py
packages/schemas/src/stocksense_schemas/  alert_events.py, workflow_events.py, portfolio_events.py
infra/
├── compose/docker-compose.workflows.yml
├── migrations/
│   ├── 0021_alert_rules_notifications.sql
│   ├── 0022_analysis_runs_cache.sql
│   └── 0023_positions_snapshot.sql
└── grafana/dashboards/workflows-alerts.json
tests/
├── unit/        DSL parsing, each evaluator, dedup/cooldown
├── integration/ deep analysis end-to-end; alert end-to-end
├── fault/       kill worker mid-DeepAnalysis → resumes; kill during EOD → resumes
└── replay/      EodWorkflow on a recorded day == Phase 04/05 outputs
```

## 8. Deliverables

1. Temporal workers and four workflows.
2. Deep analysis with streaming progress and caching.
3. Sentinel and notification centre.
4. Portfolio sync and portfolio-aware chat.
5. Workflows & alerts dashboard.

## 9. Acceptance criteria

- [ ] Deep analysis streams stage events to the UI; cached results return immediately when fresh.
- [ ] Killing a worker mid-deep-analysis: the run resumes and completes without duplicate evidence.
- [ ] EOD runs automatically after close on trading days and skips holidays.
- [ ] A rule "de-rating > 40% on any holding" fires once (not repeatedly) when crossed, with cause
      links, and respects its cooldown.
- [ ] Alerts arrive in the browser in real time over WS.
- [ ] Chat questions about "my holdings" use the synced portfolio; values are redacted from LLM
      prompts unless needed (verified in gateway logs).
- [ ] Budget exhaustion mid-run produces a labelled partial result.

## 10. Tests

See tree. Also a soak test: run a full simulated trading day via replay with alerts and deep
analyses triggered on schedule; verify no stuck workflows.

## 11. Metrics to record

Deep-analysis duration per stage (p50/p95), cost per run, alert volume per day, false-positive
feedback (manual marking), EOD workflow duration.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Non-deterministic workflow code | All I/O in activities; lint/tests per Temporal guidance |
| Alert fatigue | Material-change thresholds, cooldowns, severities, daily digest option |
| Duplicate side effects on retry | Idempotent activities keyed by run ID + stage |
| Long EOD blocking next day | Timeouts, partial completion reporting, alerts on overrun |

## 13. Items to verify in this phase

V9.

## 14. Outcome log

| Item | Result |
|---|---|
| Deep analysis p95 | |
| Cost per deep analysis | |
| Alerts/day | |
| EOD duration | |
| Date completed | |

### 14.x Follow-up (2026-11-17): the daily run, end to end

| Item | Result |
|---|---|
| EOD duration | 78.6 s for the whole workflow on 2026-11-17, including refreshing 350 daily bars (50 symbols) from the broker, 150 forecasts and 150 beliefs, the Sentinel and reconciliation |
| Scheduled run | The `eod-daily` schedule fired and completed on its own through its catch-up window after the worker came up; it had not run before because Temporal and the worker were not started and no step refreshed the daily bars |

The workflow is now `refresh_daily_bars` (retries about four hours for the broker's candle), then the
EOD cycle, then proposals. Alerts per day and deep-analysis p95 and cost are not measured yet.

## 15. Handoff to Phase 07

Phase 07 needs: Temporal signals and timers (approval waits), the Sentinel/notification channel for
approval requests, portfolio snapshots for exposure checks, and the Skeptic `proposal_sanity` stub
to implement fully.

## 16. Status update (2026-10-07)

Built and checked against a real Temporal server (`localhost:7233`):

- Killing the worker in the middle of a deep analysis, then starting a fresh one, completes the run
  with each stage once and one saved report. A second start for the same snapshot joins the run.
- The EOD workflow is registered as a daily schedule at 16:00 IST on weekdays (`backend/scripts/temporal_schedule`).
  A holiday run is a clean no-op.
- Sentinel rules fire once per crossing, respect cooldowns, and do not re-fire on rerun. On real
  beliefs, a range rule wrote 50 alerts on its first run and none on the second.

Not built: a WebSocket alert channel (the page polls), portfolio sync from a broker, SSE progress
for deep analysis, and the fast-refresh hooks for stale beliefs in chat.

### 2026-10-13 update

Built: a WebSocket alert channel, replacing the dev dashboard's fetch-on-tab-open pattern. A
written alert is published on a Redis `alerts` channel (`_publish_alert` in
`services/auditor/src/stocksense_auditor/sentinel_job.py`, best-effort - a publish failure is
logged and swallowed, never allowed to fail the Sentinel run that already durably wrote the alert
to `ledger.alerts`). The push gateway's new `AlertRelay` (`services/push/src/stocksense_push/
relay.py`) subscribes to that channel and fans each alert out immediately (no conflation - alerts
are already cooldown-limited upstream) to any WebSocket session subscribed to the `alerts`
channel, mirroring the existing `live:{symbol}` quote relay. The ops page connects on sign-in,
merges live alerts with its fetched history by `alert_id`, and shows an unseen-count badge.
Verified with `uv run --package stocksense-push pytest services/push/tests` and `uv run --package
stocksense-auditor pytest services/auditor/tests/test_sentinel_job.py`.

Still not built at that point: portfolio sync from a broker (Gate A, needs a live account); SSE
progress for deep analysis; the fast-refresh hooks for stale beliefs in chat.

Also built in this update:

- SSE progress for deep analysis: `GET /v1/analysis/{workflow_id}/stream` polls
  `DeepAnalysisWorkflow`'s existing `progress` Temporal query and streams a `stage` event per new
  stage, then `done` with the completed report (or `error` for an unknown id). The underlying
  `handle.query("progress")` call was already proven against a real Temporal server by
  `workflows/tests/integration/test_durability.py`, which still passes (3 passed, including a
  worker-kill mid-analysis case).
- Fast-refresh hooks for stale beliefs in chat: a belief answer older than 4 calendar days (the
  same threshold `stocksense_auditor.beliefs.STALE_CALENDAR_DAYS` uses) states its age and starts,
  or joins, today's `EodWorkflow` via a new `start_eod_refresh` helper
  (`workflows/src/stocksense_workflows/client.py`) - fire-and-forget, never blocking the chat
  response on a full day's recompute. Also fixed a latent gap this surfaced: a second start after
  the first run already completed raised `WorkflowAlreadyStartedError` rather than joining the
  finished run; `start_eod_refresh` now falls back to the existing handle by id. Verified live
  against the real Temporal server (joining running / completed / repeat-after-completed runs).
- The Skeptic's `proposal_sanity` check, in full (handed off from here to Phase 07 - see
  `docs/PHASE-07-risk-oms-paper-trading.md`'s 2026-10-13 update for what was actually built and
  where it was wired in).

Portfolio sync from a broker remains not built (Gate A, needs a live account).
