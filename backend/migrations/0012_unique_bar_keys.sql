-- Bars are keyed by (symbol, bar_start). Before this migration nothing enforced that, so every
-- backfill run inserted its bars again: the 2026-10-05 check found about 3x duplicate daily rows
-- and 2.4x duplicate minute rows. The duplicates were identical copies, so keeping one per key
-- loses nothing. Unique indexes include bar_start, the hypertable partition column, as Timescale
-- requires. Writers now use ON CONFLICT DO NOTHING; the live 1m path writes only finalised bars,
-- so the first write for a key is the final one.

DELETE FROM market.bars_1d a
USING market.bars_1d b
WHERE a.symbol = b.symbol
  AND a.bar_start = b.bar_start
  AND a.ctid > b.ctid;

DELETE FROM market.bars_1m a
USING market.bars_1m b
WHERE a.symbol = b.symbol
  AND a.bar_start = b.bar_start
  AND a.ctid > b.ctid;

CREATE UNIQUE INDEX ux_market_bars_1d_symbol_bar_start ON market.bars_1d (symbol, bar_start);
CREATE UNIQUE INDEX ux_market_bars_1m_symbol_bar_start ON market.bars_1m (symbol, bar_start);
