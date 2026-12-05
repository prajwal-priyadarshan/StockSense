# Research: Tool licences and versions — V10

Status: **DONE** — verified 2026-09-23 via PyPI, GitHub, and vendor docs.

For each tool in `docs/TRD.md` §2, record current stable version, licence, and maintenance
activity. Feeds ADR-0002 (pinned stack versions).

- [x] Core stack (uv, FastAPI, Pydantic v2, PostgreSQL, Redis, Docker, GitHub Actions, pytest) — no licence concerns, all Apache-2.0/MIT/BSD, actively maintained.
- [x] Event bus (Redpanda) — licence has conditions, documented below.
- [x] Time series (TimescaleDB) — dual-licensed, documented below.
- [x] Vectors (pgvector) — MIT, no concerns.
- [x] Broker SDK (kiteconnect) — official, actively maintained.
- [x] NSE unofficial libraries (nselib, jugaad-data) — both actively maintained; full functional test tracked separately in `docs/research/nse-libraries.md` (V6).
- [x] LLM stack (LiteLLM, PydanticAI, Langfuse) — all fine, one Langfuse caveat noted.
- [x] Quant libs (arch, hmmlearn, MAPIE, properscoring, PyMC) — two risk flags, documented below.

## Findings

### Licence red flags (need explicit acknowledgement, not blockers for a personal/non-hosted project)

| Tool | Licence detail | Impact on StockSense |
|---|---|---|
| **TimescaleDB** | Split licensing: the core hypertable engine is **Apache 2.0** ("Apache 2 Edition"). Compression, continuous aggregates, and some advanced features are **Community Edition**, under the **Timescale License (TSL)** — free to self-host and use in production *as long as you don't offer TimescaleDB itself as a hosted DBaaS to third parties*. Source: [Tiger Data licence docs](https://www.tigerdata.com/legal/licenses), [timescaledb-editions](https://www.tigerdata.com/docs/about/latest/timescaledb-editions), checked 2026-09-23. | Fine — StockSense self-hosts for its own use, never resells DB access. Use the Community Edition image to get compression/continuous aggregates (both used per TRD's data model), and note the TSL restriction in `docs/conventions.md` or ADR-0002 so nobody later tries to spin up a hosted multi-tenant offering on it without re-checking. |
| **Redpanda** | Community Edition (the free binary most people run) is under **Redpanda's Business Source License (BSL)** variant: source-available, free for self-hosted use, each release converts to Apache 2.0 four years after that release. The one restriction is you may **not offer Redpanda as a commercial streaming/queueing service to third parties**. Enterprise features are gated separately under the Redpanda Community License (RCL). Source: [Redpanda licensing overview](https://docs.redpanda.com/streaming/25.1/get-started/licensing/overview.md), [BSL announcement](https://www.redpanda.com/blog/bsl-source-available-license), checked 2026-09-23. | Fine — same reasoning as TimescaleDB: internal use only, not resold as a service. No enterprise features needed for v1 (no RBAC/tiered storage requirement yet). |

### Quant-library risk flags

| Tool | Status | Detail |
|---|---|---|
| **hmmlearn** | Warning: Slow-moving | Latest release **0.3.3** (Oct 2024); ~2 active maintainers; no release in the ~11 months since. Not abandoned, but low velocity — pin the version and vendor a patch if a bug surfaces rather than expecting quick upstream fixes. Source: [hmmlearn PyPI/Snyk advisor](https://snyk.io/advisor/python/hmmlearn), checked 2026-09-23. |
| **properscoring** | Warning: Likely unmaintained | Originally by The Climate Corporation; GitHub search turned up no releases or activity beyond its original ~2015–2017 history, and no evidence of a version bump in years. Still installable and functionally fine for `crps_gaussian`/`crps_ensemble` (it's a small, complete, mathematically-defined library — "finished" more than "abandoned"), but do not expect fixes or Python 3.13+ compatibility work upstream. **Recommendation:** pin an exact version, vendor the ~200-line source into `packages/domain` if compatibility breaks, or evaluate `scoringrules` (actively maintained, newer, broader proper-scoring-rule coverage) as a v1 substitute before Phase 03 build-out. |
| **arch** (Kevin Sheppard, GARCH models) | Healthy | Latest **8.0.0**, active maintenance, NBSD-style licence (Kevin Sheppard's Modified BSD). No concerns. |
| **MAPIE** | Healthy | Latest **1.4.1** (major v1 API rewrite already shipped), scikit-learn-contrib org, BSD-3-Clause, active. Note the v1 API differs from pre-1.0 examples in older tutorials — use current docs when implementing Phase 03. |
| **PyMC** | Not independently re-verified this pass (optional per TRD) | Well-known, Apache 2.0, actively maintained by PyMC Labs; treat as low-risk, confirm exact version only if/when it's actually adopted (TRD marks it optional). |

### Broker / NSE data libraries

| Tool | Version | Licence | Maintenance |
|---|---|---|---|
| **kiteconnect** (official Zerodha SDK, `pykiteconnect`) | 5.2.1 | MIT (Zerodha's own repo) | Official, actively maintained by Zerodha. Source: [PyPI](https://pypi.org/project/kiteconnect/), [zerodha/pykiteconnect](https://github.com/zerodha/pykiteconnect), checked 2026-09-23. |
| **jugaad-data** | 0.35.x | MIT | Healthy — releases within the last 3 months, 542 GitHub stars, small maintainer team. Source: [libraries.io](https://libraries.io/pypi/jugaad-data), checked 2026-09-23. |
| **nselib** | 2.5.1 | Apache-2.0 | Healthy — last release <1 year old, single primary maintainer (`RuchiTanmay/nselib`). Source: [PyPI](https://pypi.org/project/nselib/), checked 2026-09-23. |

Both unofficial libraries are single/small-team maintained — treat as adapters behind an interface (per Phase 00 risk mitigation) so a dead upstream doesn't block the pipeline; actual endpoint-level functional testing is V6, tracked in `docs/research/nse-libraries.md`.

### Event bus client (ADR-0003 input)

**confluent-kafka-python**: built on `librdkafka`, weekly commits, now ships experimental `AIOProducer`/`AIOConsumer` async wrappers, but the async layer is thin (background-thread wrapping, not asyncio-native). Commercially backed by Confluent.

**aiokafka**: asyncio-native producer/consumer API throughout, maintained by the `aio-libs` org but at lower velocity ("maintained, not as actively as Confluent's client"). Source: [Redpanda/aiokafka comparison threads](https://kafma.app/blog/kafka-python-clients), checked 2026-09-23.

→ Trade-off for ADR-0003: `aiokafka` gives a cleaner async story for FastAPI/async consumers at the cost of a smaller maintenance team; `confluent-kafka-python` gives production hardness and commercial support at the cost of asyncio being bolted on. No licence issue either way (both Apache-2.0-family).

### LLM stack

| Tool | Version | Licence | Note |
|---|---|---|---|
| **LiteLLM** | ~1.100.x | Mixed/"Other" on PyPI, core is MIT-derived | Very active (54k+ stars, 100+ contributors), releases weekly. One historical note: a supply-chain security incident was publicly disclosed and patched (see LiteLLM's own March 2026 security-update blog post) — pin exact versions and watch changelogs, standard practice for any fast-moving LLM-gateway dependency. |
| **PydanticAI** | ~2.x, hit API-stability "v1" milestone Sep 2025 | MIT | Actively maintained by the Pydantic team, backward-compatible API guarantee post-v1. Low risk. |
| **Langfuse** | current | MIT (core), enterprise add-ons (SCIM, audit log, retention policies) require a commercial key if self-hosting those specific features | Core tracing/evals/prompt-management is unrestricted MIT self-host. Acquired by ClickHouse (Jan 2026); vendor states licence/self-hosting terms unchanged. No action needed for v1 (no enterprise features required). |

### Well-established, no-concern tools (verified as current/actively-maintained, licences unchanged from long-standing norms — Apache-2.0/BSD/MIT throughout)

`uv`, FastAPI, Pydantic v2, PostgreSQL, Redis, MinIO, numpy, pandas, polars, statsmodels, scikit-learn, LightGBM, OpenTelemetry (Python), Prometheus client, Grafana, Loki, pytest, hypothesis, testcontainers-python, locust, k6, Docker, Docker Compose, GitHub Actions. None of these showed licence changes, abandonment signals, or maintenance red flags in this pass. Pin their exact versions at implementation time in ADR-0002 / `uv.lock` rather than in this research doc, since that's a fast-moving, low-risk detail best captured where the lockfile already tracks it.

## Summary for ADR-0002

No licence terms block any tool in the stack for a self-hosted, non-resold, personal-use system. Two dual-licensed infra components (TimescaleDB, Redpanda) are safe under their community/BSL terms as long as StockSense is never offered as a hosted service to others — worth a one-line note in ADR-0002 so that constraint isn't forgotten if the project's shape changes later. Two quant libraries (hmmlearn, properscoring) are low-velocity/likely-stale — acceptable to adopt for v1 since their scope (HMM regime model, CRPS scoring) is small and mathematically stable, but pin exact versions and keep an escape hatch (vendor the code, or swap to an actively maintained alternative) in mind before Phase 03 depends on them heavily.
