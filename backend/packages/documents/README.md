# stocksense_documents

StockSense document pipeline: content dedup, chunking, symbol tagging and embeddings for the
News and Filings Scouts (PHASE-05 §6.2).

Location: `backend/packages/documents` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `chunking.py` | Chunk a document's raw text for embedding (PHASE-05 §6.2.3). Word-based with overlap, so a claim split across a chunk boundary still appears whole in at leas... |
| `embedding.py` | Text embedding for pgvector similarity search (PHASE-05 §6.2.3, V11). |
| `hashing.py` | Dedup key for a document (PHASE-05 §6.2.1): "dedup by content hash", not by the source's own id, so the same story re-fetched under a different id is still r... |
| `tagging.py` | Rule-based symbol tagging (PHASE-05 §6.2.2): "ticker/name dictionary first". An LLM fallback for ambiguous items is not built - ambiguous items are simply le... |

## Tests

From `backend/`:

```bash
uv run pytest packages/documents/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
