# ADR 0002: Pinned stack versions

Status: accepted
Date: 2026-09-22 (accepted 2026-09-23)

Context: `TRD.md` §2 intentionally leaves versions unpinned pending Phase 00 research. Every
service will depend on these pins via the uv workspace lockfile.

Decision: Pin the versions below, per `docs/research/tooling.md`. Exact patch versions for the
"well-established" row are captured in `uv.lock` at implementation time rather than duplicated
here, since the lockfile is the source of truth for those and re-verifying this ADR on every patch
bump adds no value.

| Tool | Pinned version | Note |
|---|---|---|
| Python | 3.11.x | |
| FastAPI / Uvicorn | latest stable at implementation time (pin via `uv.lock`) | |
| Pydantic | v2, latest minor (pin via `uv.lock`) | |
| Redpanda | latest stable | BSL — self-hosted personal use only, not resold as a service |
| Temporal Python SDK | latest stable (pin via `uv.lock`) | |
| PostgreSQL / TimescaleDB | latest stable; TimescaleDB Community Edition image | TSL for compression/continuous-aggregate features — same self-host-only restriction as Redpanda |
| pgvector | latest stable | MIT |
| Redis | latest stable | |
| MLflow | latest stable | |
| Dagster | latest stable | |
| LiteLLM | ~1.100.x | Pin exact version; had a disclosed-and-patched supply-chain incident (Mar 2026) — watch changelogs |
| PydanticAI | ~2.x (post API-stability v1, Sep 2025) | |
| Langfuse | current | MIT core; enterprise add-ons need a commercial key, not needed for v1 |
| kiteconnect (pykiteconnect) | 5.2.1 | Official Zerodha SDK, MIT |
| jugaad-data | 0.35.x | MIT, healthy |
| nselib | 2.5.1 | Apache-2.0, healthy |
| confluent-kafka-python / aiokafka | see ADR-0003 | Both Apache-2.0-family, no licence issue |
| arch | 8.0.0 | Modified BSD |
| MAPIE | 1.4.1 | BSD-3-Clause; v1 API differs from older tutorials |
| hmmlearn | 0.3.3 | Warning: slow-moving (~2 maintainers, no release in ~11 months) — pin exact version, vendor a patch if needed |
| properscoring | pin exact installed version | Warning: likely unmaintained — evaluate `scoringrules` as a replacement before Phase 03 depends on it heavily |
| PyMC | not adopted yet (optional) | confirm version only if/when actually used |

Licence note: TimescaleDB (Community Edition features) and Redpanda are both dual-licensed
(Timescale License / BSL respectively) — free to self-host and run in production, restricted only
from being resold as a hosted service to third parties. StockSense is personal-use and
self-hosted, so this does not block adoption; re-check before ever offering StockSense's
infrastructure as a service to others.

Alternatives considered: N/A — this ADR records facts, not a design choice.

Consequences: CI and lockfiles are now reproducible against these pins. `hmmlearn` and
`properscoring` are accepted with an explicit escape hatch (vendor or replace) rather than treated
as risk-free dependencies.

Verification notes: See `docs/research/tooling.md` (verified 2026-09-23).
