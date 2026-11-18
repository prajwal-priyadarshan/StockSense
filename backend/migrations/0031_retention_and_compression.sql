-- Retention and compression for the time-series tables (REMAINING-WORK M-02, TRD §8.4 decision).
--
-- One-second bars are a short-lived working set: a single session produced 116 MB, almost all of
-- it never read again once the minute bars exist. Keep seven days (enough to replay and debug a
-- week), compress after one day, then drop. Minute bars and features are the history the models
-- learn from, so they are kept forever and only compressed once they are two weeks old. Daily bars
-- are tiny and untouched. The continuous aggregates read the minute bars, so none of this changes
-- what they show.
ALTER TABLE market.bars_1s SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'bar_start DESC'
);
SELECT add_compression_policy('market.bars_1s', INTERVAL '1 day', if_not_exists => TRUE);
SELECT add_retention_policy('market.bars_1s', INTERVAL '7 days', if_not_exists => TRUE);

ALTER TABLE market.bars_1m SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'bar_start DESC'
);
SELECT add_compression_policy('market.bars_1m', INTERVAL '14 days', if_not_exists => TRUE);
