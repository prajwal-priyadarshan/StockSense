-- Quarterly results (MULTI-AGENT-PLATFORM-PLAN phase 4), in rupees crore. `published` is the day
-- the market could first know the figures: analysis never sees a quarter before it. A restatement
-- is a new row with a later date; importing the same publication again corrects a typing mistake.

CREATE TABLE market.financial_results (
    symbol TEXT NOT NULL,
    period_end DATE NOT NULL,
    basis TEXT NOT NULL CHECK (basis IN ('consolidated', 'standalone')),
    published DATE NOT NULL CHECK (published > period_end),
    revenue DOUBLE PRECISION,
    net_profit DOUBLE PRECISION,
    operating_profit DOUBLE PRECISION,
    eps DOUBLE PRECISION,
    source TEXT NOT NULL,
    url TEXT,
    imported_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, period_end, basis, published)
);

COMMENT ON TABLE market.financial_results IS 'class: S';

SELECT platform.apply_class_grants();
