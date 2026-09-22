# ADR 0010: Data sources for news/filings/flows

Status: proposed — **blocked on `docs/research/news-sources.md` (V7) and `docs/research/nse-libraries.md` (V6)**
Date: 2026-09-22

Context: Phase 05's evidence extraction and Phase 04's belief layer need concrete, licensed
sources for news, corporate filings, and market flow data (FII/DII, bulk/block deals).

Decision: Not yet made — depends on which candidates in `docs/research/news-sources.md` have
acceptable terms and a working programmatic access path, and which `nselib`/`jugaad-data`
endpoints prove reliable in `docs/research/nse-libraries.md`.

Alternatives considered: N/A pending research.

Consequences: Evidence-ledger source adapters (Phase 04/05) cannot be finalised until this is
accepted; earlier phases (00–03) do not depend on it.

Verification notes: See `docs/research/news-sources.md`, `docs/research/nse-libraries.md`.
