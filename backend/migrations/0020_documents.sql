-- News/filings documents, chunks and embeddings (PHASE-05 §6.2, V11). `docs` schema and the
-- `vector` extension both already exist from migration 0001.
--
-- `embedding_model` is recorded per chunk (PHASE-05 §6.2.3: "embed chunks (embedding model
-- recorded) into pgvector") so a later switch to a different/better embedding model never mixes
-- incomparable vectors silently - a similarity query always filters by model.

CREATE TABLE docs.documents (
    document_id TEXT PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('news', 'filings')),
    source_name TEXT NOT NULL, -- which adapter produced this, e.g. 'google_news_rss'
    content_hash TEXT NOT NULL, -- dedup key: sha256 of the normalised title+body
    title TEXT NOT NULL,
    url TEXT,
    symbols TEXT[] NOT NULL DEFAULT '{}', -- rule-based tagging (PHASE-05 §6.2.2); may be empty
    published_at TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ NOT NULL,
    raw_text TEXT NOT NULL,
    story_cluster_id TEXT -- near-duplicate cluster; NULL until clustering runs
);

-- Dedup by content, not by document_id, so the same story re-fetched from the same adapter is
-- never stored twice even if the source gives it a different id on a later poll.
CREATE UNIQUE INDEX uq_docs_documents_source_content_hash
    ON docs.documents (source_name, content_hash);
CREATE INDEX ix_docs_documents_symbols ON docs.documents USING GIN (symbols);
CREATE INDEX ix_docs_documents_published_at ON docs.documents (published_at DESC);

CREATE TABLE docs.document_chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES docs.documents (document_id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding VECTOR(256) NOT NULL,
    UNIQUE (document_id, chunk_index)
);

-- IVFFlat over cosine distance. `lists` is low because this table starts empty in a self-hosted,
-- single-tenant deployment (ADR-0002) - rebuild with a higher `lists` once it holds enough rows
-- for IVFFlat's own tuning advice (~rows/1000) to matter.
CREATE INDEX ix_docs_document_chunks_embedding ON docs.document_chunks
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 10);
