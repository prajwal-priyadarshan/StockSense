# stocksense_news_scout

Collects filings and news about the universe and reads them for company events, each backed by words quoted from
the document. No feed is configured by default; see [`DATA-SOURCES.md`](../../../../docs/DATA-SOURCES.md).

Location: `backend/services/scouts/news` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `main.py` | One collection pass by hand; the daily workflow runs the same pass |
| `collect.py` | The pass: read feeds, group stories, read new documents with the model |
| `sources.py` | Which feeds are polled and how a failing one is left alone |
| `rss.py` | RSS 2.0 parser, including the exchange's Indian-time dates |
| `ingest.py` | Keep the raw page, store documents about universe companies, cluster stories |
| `scout.py` | De-duplicate, tag, chunk, embed and store documents |
| `extract.py` | Queue that reads each document once per prompt version |

## Tests

From `backend/`:

```bash
uv run pytest services/scouts/news/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
