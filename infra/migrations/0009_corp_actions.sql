-- market.corp_actions: splits, bonuses, dividends (PHASE-02 §6.3.3). Raw bars stay unadjusted;
-- an adjustment view is added once a later phase actually consumes adjusted series.
CREATE TABLE market.corp_actions (
    symbol TEXT NOT NULL,
    action_type TEXT NOT NULL, -- 'split' | 'bonus' | 'dividend'
    ex_date DATE NOT NULL,
    ratio_from DOUBLE PRECISION, -- e.g. a 1:5 split -> ratio_from=1, ratio_to=5
    ratio_to DOUBLE PRECISION,
    dividend_amount DOUBLE PRECISION,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, action_type, ex_date, known_time)
);

CREATE INDEX ix_market_corp_actions_symbol_ex_date ON market.corp_actions (symbol, ex_date DESC);
