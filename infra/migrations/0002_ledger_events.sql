-- ledger.events: an append-only copy of every event on the bus (TRD §6.1, §8.4).
-- Facts are insert-only (ARCHITECTURE §3.3 / P4): there is no UPDATE or DELETE path for this
-- table in the application layer (packages/data_access `BitemporalRepository.insert_fact`) —
-- corrections are new rows, never edits.
--
-- Partitioned by month on `known_time`, per TRD §8.4. Postgres requires the partition key to be
-- part of any primary key, hence `(event_id, known_time)` rather than `event_id` alone.

CREATE TABLE ledger.events (
    event_id UUID NOT NULL,
    event_type TEXT NOT NULL,
    schema_version INT NOT NULL,
    symbol TEXT,
    valid_time TIMESTAMPTZ NOT NULL,
    known_time TIMESTAMPTZ NOT NULL,
    producer TEXT NOT NULL,
    causation_id UUID,
    correlation_id UUID NOT NULL,
    snapshot_id TEXT,
    trace JSONB NOT NULL DEFAULT '{}'::jsonb,
    payload JSONB NOT NULL,
    PRIMARY KEY (event_id, known_time)
) PARTITION BY RANGE (known_time);

CREATE INDEX ix_ledger_events_symbol_known_time ON ledger.events (symbol, known_time);
CREATE INDEX ix_ledger_events_event_type_known_time ON ledger.events (event_type, known_time);

-- Creates the partition for `for_month`'s calendar month if it doesn't already exist. Call this
-- ahead of each month boundary (a scheduled job is added once a phase actually needs one — for
-- now, `run_migrations`/an operator calls it manually, or a later migration seeds more months).
CREATE OR REPLACE FUNCTION ledger.ensure_events_partition(for_month date)
RETURNS void AS $$
DECLARE
    partition_start date := date_trunc('month', for_month);
    partition_end date := partition_start + interval '1 month';
    partition_name text := format('events_%s', to_char(partition_start, 'YYYY_MM'));
BEGIN
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS ledger.%I PARTITION OF ledger.events '
        'FOR VALUES FROM (%L) TO (%L)',
        partition_name, partition_start, partition_end
    );
END;
$$ LANGUAGE plpgsql;

-- Seed enough partitions to cover local development starting today.
SELECT ledger.ensure_events_partition(CURRENT_DATE);
SELECT ledger.ensure_events_partition((CURRENT_DATE + INTERVAL '1 month')::date);
