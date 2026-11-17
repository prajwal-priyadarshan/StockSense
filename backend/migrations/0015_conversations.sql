-- Chat sessions and messages (PHASE-05 §6.9). Messages are append-only. Assistant messages keep
-- the facts they were built from, so an answer can be audited against the data it used.
CREATE TABLE ledger.conversations (
    session_id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES app.users (user_id),
    created_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ledger.messages (
    message_id UUID PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES ledger.conversations (session_id),
    seq INT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    intent TEXT,
    symbol TEXT,
    facts JSONB NOT NULL DEFAULT '[]'::jsonb,
    answer_source TEXT,
    violations JSONB NOT NULL DEFAULT '[]'::jsonb,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, seq)
);
