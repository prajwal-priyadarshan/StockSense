-- 0012 made (symbol, bar_start) unique on bars_1d and bars_1m but missed bars_1s. The 1-second
-- table is the one the live path writes, and its writer uses ON CONFLICT (symbol, bar_start), so
-- the first live session failed every write with "no unique or exclusion constraint matching the
-- ON CONFLICT specification" (found 2026-11-17, the first time real ticks reached the stream
-- engine). Remove any duplicate rows first, then add the unique index. It includes bar_start,
-- the hypertable partition column, as Timescale requires.

DELETE FROM market.bars_1s a
USING market.bars_1s b
WHERE a.symbol = b.symbol
  AND a.bar_start = b.bar_start
  AND a.ctid > b.ctid;

CREATE UNIQUE INDEX ux_market_bars_1s_symbol_bar_start ON market.bars_1s (symbol, bar_start);
