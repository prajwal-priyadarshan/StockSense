-- What each analyst agent said about each stock (MULTI-AGENT-PLATFORM-PLAN phase 2). Appended
-- only; a report's id is a digest of its content, so an unchanged rerun adds nothing.
CREATE TABLE ledger.agent_reports (
    report_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    agent TEXT NOT NULL,
    as_of DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'no_data', 'failed')),
    stance TEXT NOT NULL CHECK (stance IN ('positive', 'neutral', 'negative')),
    summary TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    data_through DATE,
    known_time TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_agent_reports_latest ON ledger.agent_reports (symbol, agent, as_of DESC, known_time DESC);

COMMENT ON TABLE ledger.agent_reports IS 'class: S';

SELECT platform.apply_class_grants();

-- A deep-analysis report keeps what each analyst said and what the Skeptic held against it.
ALTER TABLE ledger.analysis_reports
    ADD COLUMN agents JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN challenges JSONB NOT NULL DEFAULT '[]'::jsonb;
