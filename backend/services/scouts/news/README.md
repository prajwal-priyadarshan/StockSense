# stocksense_news_scout

StockSense News Scout (PHASE-05 §6.2): polls an RSS feed, dedups by content hash, tags
symbols, chunks and embeds into pgvector.

No default feed URL is configured (see `main.py`). The adapter (`rss.py`) parses any RSS 2.0
feed, but which feed you are allowed to poll automatically is a rights question this code cannot
answer for you - check the feed's own terms before pointing this at it. Google News' RSS, for
example, states in its own `<copyright>` element that the feed "is made available solely for the
purpose of rendering ... results within a personal feed reader for personal, non-commercial use"
and that "any other use ... is expressly prohibited" - unambiguously not a licence to ingest it
into a trading research pipeline, so this scout is not wired to it. A feed whose terms do permit
this (a paid news API with a commercial/developer licence, or a company's own investor-relations
press-release RSS) is a configuration change away once you have one.

Location: `backend/services/scouts/news` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `main.py` | News Scout entrypoint (PHASE-05 §6.2): a batch job, run on a poll cadence (e.g. every few minutes during market hours), not a persistent service - the same s... |
| `rss.py` | A generic RSS 2.0 parser (PHASE-05 §6.2.1). Deliberately source-agnostic: it knows the RSS schema, not any particular provider, so which feed is safe/license... |
| `scout.py` | Turn fetched RSS items into stored, chunked, embedded documents (PHASE-05 §6.2.1-6.2.3). |

## Tests

From `backend/`:

```bash
uv run pytest services/scouts/news/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
