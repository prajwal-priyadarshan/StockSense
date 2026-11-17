-- Continuous aggregates: 5m/15m/1h bars derived from bars_1m (TRD §8.4).
CREATE MATERIALIZED VIEW market.bars_5m
WITH (timescaledb.continuous) AS
SELECT
    symbol,
    time_bucket('5 minutes', bar_start) AS bar_start,
    first(open, bar_start) AS open,
    max(high) AS high,
    min(low) AS low,
    last(close, bar_start) AS close,
    sum(volume) AS volume
FROM market.bars_1m
GROUP BY symbol, time_bucket('5 minutes', bar_start)
WITH NO DATA;

CREATE MATERIALIZED VIEW market.bars_15m
WITH (timescaledb.continuous) AS
SELECT
    symbol,
    time_bucket('15 minutes', bar_start) AS bar_start,
    first(open, bar_start) AS open,
    max(high) AS high,
    min(low) AS low,
    last(close, bar_start) AS close,
    sum(volume) AS volume
FROM market.bars_1m
GROUP BY symbol, time_bucket('15 minutes', bar_start)
WITH NO DATA;

CREATE MATERIALIZED VIEW market.bars_1h
WITH (timescaledb.continuous) AS
SELECT
    symbol,
    time_bucket('1 hour', bar_start) AS bar_start,
    first(open, bar_start) AS open,
    max(high) AS high,
    min(low) AS low,
    last(close, bar_start) AS close,
    sum(volume) AS volume
FROM market.bars_1m
GROUP BY symbol, time_bucket('1 hour', bar_start)
WITH NO DATA;

-- Keep them current as new 1m bars land.
SELECT add_continuous_aggregate_policy('market.bars_5m',
    start_offset => INTERVAL '1 day', end_offset => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes');
SELECT add_continuous_aggregate_policy('market.bars_15m',
    start_offset => INTERVAL '1 day', end_offset => INTERVAL '15 minutes',
    schedule_interval => INTERVAL '15 minutes');
SELECT add_continuous_aggregate_policy('market.bars_1h',
    start_offset => INTERVAL '2 days', end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');
