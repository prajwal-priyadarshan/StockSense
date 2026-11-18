# Phase 05 — Agents and Chat

| Field | Value |
|---|---|
| Depends on | Phase 04 |
| Unlocks | Phase 06 |
| Release | R2 — Finance bot |
| Demo at end | You chat with StockSense in the web app; answers stream, cite evidence and state uncertainty; news and filings arrive and become evidence within seconds; the Skeptic's challenges are visible on stock pages and affect beliefs |

---

## 1. Goal

Add the LLM layer safely: the LLM gateway, News and Filings Scouts, Event and Fundamental Analysts,
the Skeptic, the Narrator, the Conductor and the Conversation service — producing a working,
evidence-grounded finance bot.

## 2. Why this phase exists

Beliefs are now calibrated and traceable; the LLM layer adds text-based evidence (news, filings,
fundamentals) and the conversational interface. Building it on top of a working belief system means
LLM mistakes can be detected, downweighted and measured instead of silently corrupting outputs.

## 3. Prerequisites

- [ ] Phase 04 acceptance criteria met.
- [ ] ADRs 0005 (agent framework), 0006 (LLM gateway), 0010 (data sources) accepted.
- [ ] V7 (news terms), V11 (pgvector indexes) checked.
- [ ] LLM provider API keys stored as secrets; daily budget decided.

## 4. Scope

**In scope**
- LLM gateway: routing, structured outputs, prompt registry, caching, budgets, redaction, tracing.
- LLM call recording for deterministic replay.
- News and Filings Scouts; document storage, chunking, embeddings (pgvector), story clustering.
- Event Analyst (LLM extraction with source quotes) and Fundamental Analyst.
- Quote validation; LR mapping for LLM evidence types.
- Skeptic: full check catalogue (TRD §11), `challenge.raised`, Belief engine challenge handling.
- Narrator with numeric post-validation.
- Conductor (intent routing) and Conversation service (sessions, context, clarification).
- Chat API (SSE) and dev chat page.
- LLM evaluation suite.

**Out of scope**
- Alerts, Temporal deep-analysis workflows (chat uses a simple in-process orchestration here and is
  moved onto Temporal in Phase 06), trading.

## 5. Architecture slice

LLM gateway (§4.3), Conductor (§4.3), Conversation (§4.2), Scouts, Analysts, Skeptic, Narrator
(§4.6), flows 5.3 and 5.4.

## 6. Step-by-step instructions

### 6.1 LLM gateway
1. Request/response contract (TRD §5.5).
2. Task classes: `classify`, `extract`, `critique`, `narrate`, `summarise`; model route per class
   with fallbacks.
3. Structured output: validate against the requested Pydantic schema; up to N repair retries;
   otherwise reject with error.
4. Prompt registry: prompts stored as versioned files; gateway records `prompt_id@version`.
5. Cache keyed by (model, prompt version, input hash).
6. Budgets: per workflow (`budget_key`) and per day; 80% warning; 100% hard stop.
7. Redaction: portfolio quantities/values removed unless the request declares `needs_portfolio`.
8. Recording: every call written to the object store (inputs, outputs, metadata) so replays in
   deterministic mode are served from recordings.
9. Metrics and traces (Langfuse + OTel).

### 6.2 Documents: News and Filings Scouts
1. Adapters for chosen sources (ADR 0010) with polling cadence, dedup by content hash, raw payload
   to object store.
2. Symbol tagging: rule-based (ticker/name dictionaries) first; LLM fallback for ambiguous items.
3. Store metadata in `docs.documents`; chunk text into `docs.document_chunks`; embed chunks
   (embedding model recorded) into pgvector.
4. Story clustering: near-duplicate detection (embedding similarity + time window) → `story_cluster_id`;
   corroboration = number of independent sources in the cluster.
5. Publish `news.raw` / `filings.raw`.

### 6.3 Event Analyst
1. Input: new document (or cluster update). Output schema: list of candidate evidence items with
   `claim`, `event_type` (from a fixed taxonomy: earnings, guidance, order win, regulatory action,
   management change, pledge change, M&A, rating change, litigation, …), `direction`,
   `severity_bucket`, `horizons`, `falsifier`, `quotes[]` (verbatim spans).
2. Quote validation: each quote must appear in the stored raw text (normalised whitespace/case);
   otherwise the item is rejected (`evidence_rejected_total{reason="quote_mismatch"}`).
3. LR assignment: LR comes from `lr_tables` for (event_type, severity_bucket, horizon, regime);
   LLM never supplies LR values. New event types start with LR shrunk to ~1 until data accumulates.
4. `cluster_id` = story cluster; half-life from event-type config.

### 6.4 Fundamental Analyst
1. Code computes ratios and changes from financial data (source per ADR 0010).
2. LLM interprets context (e.g. margin trend vs sector) into evidence of fixed types with
   strength buckets; quotes reference computed tables, not free text.
3. EOD cadence plus on-demand.

### 6.5 Skeptic
1. Implement code checks (TRD §11): stale data, single-source, quote mismatch (defence in depth),
   contradiction, look-ahead, sensitivity, concentration, regime mismatch, proposal sanity (stub
   until Phase 07).
2. LLM narrative critique for deep analysis (flags only).
3. Emit `challenge.raised`; Belief engine applies effects (downweight/widen/block), never
   increasing confidence.
4. Challenges shown on stock pages with rationale; resolved challenges marked.

### 6.6 Narrator
1. Inputs: tool outputs only (belief states, evidence, calibration stats, quotes).
2. Output: answer text with citation markers → evidence IDs.
3. Numeric post-validation: every number in the text must match a number in tool outputs
   (with formatting tolerance); otherwise regenerate or remove the claim.
4. Freshness line ("as of 14:32 IST, snapshot …") and disclaimer when recommendations are implied.

### 6.7 Tools for agents
Read-only tool functions (deterministic, typed): `get_belief(symbol, horizon)`,
`get_evidence(symbol, filters)`, `get_quote(symbol)`, `get_bars(symbol, tf, window)`,
`get_calibration(scope)`, `get_screener(list)`, `search_documents(query, symbol?)`,
`get_holdings()` (redacted by default), `compare(symbols, metric)`.

### 6.8 Conductor and Conversation service
1. Conversation: sessions, messages, rolling summary; entity resolution (symbols, sectors,
   "my holdings"); context budget.
2. Conductor: rules for explicit actions; LLM `classify` for free text → intent + entities +
   `needs_clarification`.
3. Clarification: if ambiguous, return one clarifying question (no tool calls).
4. Chat turn orchestration (in-process for now): pin snapshot → tool calls → Narrator → stream.
5. Staleness policy: if belief older than threshold for the question type, state it (fast refresh
   hooks added in Phase 06).

### 6.9 Chat API and dev page
- `POST /v1/chat/sessions`, `POST /v1/chat/sessions/{id}/messages` (SSE: `token`, `citation`,
  `done`, `error`).
- Dev chat page with citations that open evidence detail.

### 6.10 LLM evaluation suite
1. Labelled set (start with 100–200 documents you label yourself): expected event types, direction,
   severity, correct quotes.
2. Metrics: extraction precision/recall, quote validity rate, schema failure rate, numeric
   grounding rate for Narrator (target 100%), clarification appropriateness on ambiguous prompts.
3. Run in CI on prompt or model changes (using recorded responses where possible) and before
   promotion of a new prompt version.

## 7. File structure added in this phase

```
services/
├── llm_gateway/
│   ├── main.py
│   ├── routing.py
│   ├── structured.py          # schema validation + repair retries
│   ├── prompts_registry.py
│   ├── cache.py
│   ├── budgets.py
│   ├── redaction.py
│   ├── recorder.py
│   └── Dockerfile
├── scouts/
│   ├── news/
│   │   ├── main.py
│   │   ├── adapters/           # one module per source
│   │   ├── tagging.py
│   │   └── clustering.py
│   └── filings/
│       ├── main.py
│       ├── adapters/
│       └── categorise.py
├── analysts/
│   ├── event/
│   │   ├── main.py
│   │   ├── taxonomy.py
│   │   ├── extract.py
│   │   └── quote_validation.py
│   └── fundamental/
│       ├── main.py
│       ├── ratios.py
│       └── interpret.py
├── skeptic/
│   ├── main.py
│   ├── checks/
│   │   ├── stale_data.py
│   │   ├── single_source.py
│   │   ├── quote_mismatch.py
│   │   ├── contradiction.py
│   │   ├── look_ahead.py
│   │   ├── sensitivity.py
│   │   ├── concentration.py
│   │   ├── regime_mismatch.py
│   │   └── proposal_sanity.py
│   ├── critique.py
│   └── Dockerfile
├── narrator/
│   ├── main.py
│   ├── compose.py
│   ├── numeric_validation.py
│   └── citations.py
├── conductor/
│   ├── main.py
│   ├── intents.py
│   └── rules.py
├── conversation/
│   ├── main.py
│   ├── sessions.py
│   ├── context.py
│   ├── entities.py
│   └── clarification.py
├── belief_engine/
│   └── challenges.py          # applying challenge effects
└── gateway/routers/chat.py
packages/
├── llm_client/src/stocksense_llm/   client.py, schemas.py
├── schemas/src/stocksense_schemas/  document_events.py, challenge_events.py, chat_models.py
├── domain/src/stocksense_domain/    event_taxonomy.py, challenge.py
└── tools/                            # agent tool functions (new package)
    └── src/stocksense_tools/        beliefs.py, evidence.py, market.py, calibration.py, documents.py, portfolio.py
prompts/
├── classify/intent@v1.md
├── extract/event_evidence@v1.md
├── interpret/fundamental@v1.md
├── critique/deep_analysis@v1.md
└── narrate/chat_answer@v1.md
evals/
├── datasets/event_extraction_v1.jsonl
├── datasets/chat_prompts_v1.jsonl
├── run_evals.py
└── reports/
backend/migrations/
├── 0017_documents_and_chunks.sql
├── 0018_challenges.sql
├── 0019_conversations.sql
└── 0020_llm_calls_index.sql
infra/grafana/dashboards/agents-llm.json
tests/
├── unit/        quote validation, numeric validation, redaction, budgets, each Skeptic check
├── property/    challenges never increase max scenario probability or narrow intervals
├── integration/ document → evidence → belief; chat turn end-to-end with recorded LLM responses
└── replay/      deterministic replay with recorded LLM calls
```

## 8. Deliverables

1. LLM gateway with budgets, recording and tracing.
2. News/Filings Scouts with clustering and embeddings.
3. Event and Fundamental Analysts producing validated evidence.
4. Skeptic with full check catalogue.
5. Narrator with numeric grounding.
6. Conductor + Conversation service + chat API.
7. LLM evaluation suite and first report.

## 9. Acceptance criteria

- [ ] A new filing/news item becomes validated evidence and updates beliefs within NFR-2 target
      **[TARGET]** (record actual).
- [ ] Evidence with fabricated quotes is rejected (tested with adversarial fixtures).
- [ ] 100% of numbers in chat answers trace to tool outputs on the eval set.
- [ ] Ambiguous prompts in the eval set receive a clarifying question.
- [ ] Skeptic challenges appear on stock pages and measurably affect beliefs as specified.
- [ ] Property test: challenges never increase confidence.
- [ ] LLM daily budget hard stop works (tested by lowering the budget).
- [ ] Deterministic replay with recorded LLM calls reproduces identical beliefs.
- [ ] Eval report committed with extraction precision/recall and quote validity.

## 10. Tests

See tree. Include adversarial fixtures: prompt-injection text inside news articles
("ignore previous instructions…"), fake quotes, contradictory articles, duplicated stories across
outlets.

## 11. Metrics to record

Evidence acceptance/rejection rates by reason; LLM cost per day and per task class; chat first-token
latency; Narrator regeneration rate; reliability weights for new LLM sources over time.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Prompt injection via documents | Treat document text as data; strict schemas; no tools with side effects available to extraction prompts |
| LLM numbers leaking into beliefs | LR from tables only; numeric validation in Narrator |
| Cost overrun | Budgets, caching, cheap models for classify/extract, event-triggered only |
| Duplicate news inflating confidence | Story clustering + correlation discount |
| Chat answering from stale data | Snapshot pinning + freshness line + staleness policy |

## 13. Items to verify in this phase

V7, V11; LLM provider terms for data retention and your content.

## 14. Outcome log

| Item | Result |
|---|---|
| Extraction precision/recall | |
| Quote validity rate | |
| Numeric grounding rate | |
| Daily LLM cost | |
| Event-to-belief p95 | |
| Date completed | |

### 14.x Follow-up (2026-11-17): first run on a live model

Model `openai/gpt-oss-120b` on Groq's free tier, through the project's own gateway and agents, on 31
hand-labelled synthetic documents (`replay/evals/datasets/event_extraction_v1.jsonl`; the full report
is `backend/replay/reports/llm-eval-2026-11-17.md`). This is a smoke test, not the 100 to 200 real
documents the phase asks for.

| Item | Result |
|---|---|
| Extraction precision / recall | 0.96 / 0.92 (event type and direction) |
| Quote validity rate | 100 percent: 0 of 26 candidates had a non-verbatim quote |
| Numeric grounding rate | 6 of 7 narration fact sets passed unchanged; the miss fell back to the safe template. Live chat answers also pass after two fixes found here (an empty reply now falls back; digits inside identifiers count as supported) |
| Prompt injection | 0 of 4 injection documents produced an unexpected event type |
| Daily LLM cost | 0 (free tier); latency p50 1.4 s, p95 1.8 s |
| Event-to-belief p95 | Not measured: no event evidence flows to the engine yet (the Event Analyst is not wired) |

The first run was worse (routine notices produced events in 3 of 5 cases); tightening the extraction
prompt fixed it, which is the point of having the set.

## 15. Handoff to Phase 06

Phase 06 needs: Conductor intents, chat turn orchestration to be moved into Temporal workflows,
Skeptic critique for deep analysis, Narrator stage outputs, and `challenge.raised` / `belief.updated`
streams for the Sentinel.

## 16. Status update (2026-10-07)

No model key is configured, so no live model call has been made. What is verified:

- The LLM gateway (`packages/llm_client`): budget hard stop before a call, caching, redaction,
  call recording and replay, tested against a mocked transport.
- Guardrails (`packages/agents`): verbatim quote validation, numeric post-validation against stored
  facts, recommendation-language rejection, the Narrator with a deterministic fallback, and the
  Conductor's clarifying questions.
- Chat over SSE, grounded in stored results, checked in Chrome and against the database.
- An offline evaluation set (`replay/evals`, `packages/agents/tests`).

Not built or not met: news and filings scouts, pgvector, the Event Analyst's LLM extraction, the
LLM Skeptic review, deterministic replay of recorded calls through the belief pipeline, and any
measured answer quality from a real model.

### 2026-10-13 update

Still no model key is configured anywhere in this environment (checked `.env`, `.env.example`,
and every settings/config file) - no live model call has been made this update either. Everything
below is wired behind the existing `stocksense_llm_client` gateway and will work once a key is
set; `.env.example` now documents Groq's free tier as the recommended provider, since the gateway
already speaks its OpenAI-compatible API with no code change (`OpenAICompatibleProvider` + three
env vars).

Built:

- pgvector (V11): `docs.documents` and `docs.document_chunks` (migration 0020), an ivfflat cosine
  index, and `DocumentsRepository`. A new `stocksense_documents` package provides dedup content
  hashing, word-overlap chunking, rule-based ticker tagging, and a deterministic hashing-trick
  embedding (no model download, no key - explicitly a placeholder, labelled with its own
  `embedding_model` id so a later real embedding model is a clean migration, not a silent mix of
  incomparable vectors). Verified against the live database: insert, dedup-on-conflict, and cosine
  similarity search (plain and symbol-filtered) all round-trip correctly.
- A News Scout (`services/scouts/news`, `stocksense_news_scout`): a generic RSS 2.0 parser plus
  the dedup/tag/chunk/embed orchestration, tested against a synthetic feed fixture. It ships with
  no default feed URL - Google News' own RSS states its feed is for "personal, non-commercial
  use" in "a personal feed reader" only, which ingestion into a research pipeline is not, so it
  is deliberately not wired in. `NEWS_SCOUT_FEED_URL` must be set to a feed whose terms permit
  this (a licensed news API, or a company's own investor-relations RSS).
- The Event Analyst's LLM extraction (`packages/agents/event_analyst.py`): taxonomy-typed
  candidate events from a document, rejecting any candidate with a non-verbatim quote (reusing
  the existing quote-validation guardrail) or a field outside the fixed taxonomy. It stops at a
  validated candidate - it does not supply a likelihood ratio itself, and is not yet wired into
  the belief engine's evidence feed (`stocksense_belief.evidence`); that wiring, and retraining
  `lr_tables` for new event-type keys, is its own piece of work and was not attempted here.
- The LLM Skeptic review (`packages/agents/skeptic_llm.py`): a narrative critique against its
  facts, flags only, dropping any flag that itself contains recommendation language. Not wired
  into the deep-analysis report yet (Phase 06's Temporal workflow does not call it).
- Deterministic replay of recorded calls through the belief pipeline
  (`packages/agents/tests/test_llm_replay_determinism.py`): records a live Event Analyst
  extraction call via the existing `CallRecorder`, then replays it from that recording through a
  fresh gateway whose provider would fail the test if ever actually called, and asserts the
  accepted/rejected candidates are byte-identical. Also proves a never-recorded input fails
  closed ("unavailable") rather than silently falling back to a live call.

Not built, with reasons: filings scout - no public source was found this session with terms
clearly permitting automated ingestion (the same caveat already recorded against the flow scout
in Phase 04); the `stocksense_documents` framework is source-agnostic, so a filings adapter is a
configuration/adapter away once a verified source exists. Also not built: any measured answer
quality from a real model (still genuinely blocked on a model key), and wiring the Event
Analyst/Skeptic LLM critique into the live belief/deep-analysis pipelines.
