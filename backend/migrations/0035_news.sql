-- Filings and news (MULTI-AGENT-PLATFORM-PLAN phase 3): what each feed sent before it was read,
-- whether each feed is working, which documents have been read for events, and the events found.

CREATE TABLE docs.feed_payloads (
    source_name TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (source_name, payload_hash)
);

CREATE TABLE docs.feed_health (
    source_name TEXT PRIMARY KEY,
    last_attempt_at TIMESTAMPTZ NOT NULL,
    last_success_at TIMESTAMPTZ,
    consecutive_failures INT NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ,
    last_error TEXT
);

-- One row per document per prompt version, so a document is read once and a new prompt reads it
-- again. `attempts` counts replies that could not be understood.
CREATE TABLE docs.extractions (
    document_id TEXT NOT NULL REFERENCES docs.documents (document_id) ON DELETE CASCADE,
    prompt_id TEXT NOT NULL,
    prompt_version INT NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'unreadable')),
    attempts INT NOT NULL DEFAULT 1,
    rejected JSONB NOT NULL DEFAULT '[]'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (document_id, prompt_id, prompt_version)
);

CREATE TABLE docs.document_events (
    event_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES docs.documents (document_id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    event_type TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('positive', 'negative', 'neutral')),
    severity TEXT NOT NULL CHECK (severity IN ('weak', 'strong')),
    horizons INT[] NOT NULL,
    claim TEXT NOT NULL,
    falsifier TEXT NOT NULL,
    quotes JSONB NOT NULL,
    prompt_id TEXT NOT NULL,
    prompt_version INT NOT NULL,
    model TEXT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_document_events_symbol ON docs.document_events (symbol, known_time DESC);

COMMENT ON TABLE docs.feed_payloads IS 'class: S';
COMMENT ON TABLE docs.feed_health IS 'class: S';
COMMENT ON TABLE docs.extractions IS 'class: S';
COMMENT ON TABLE docs.document_events IS 'class: S';

SELECT platform.apply_class_grants();
