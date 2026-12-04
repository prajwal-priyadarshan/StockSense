-- Large trades and institutional money (MULTI-AGENT-PLATFORM-PLAN phase 4). `deal_coverage`
-- records the period each imported deals file was downloaded for: a day outside every period is
-- unknown rather than free of deals.

CREATE TABLE market.deals (
    symbol TEXT NOT NULL,
    trade_date DATE NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('bulk', 'block')),
    client TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity DOUBLE PRECISION NOT NULL CHECK (quantity > 0),
    price DOUBLE PRECISION NOT NULL CHECK (price > 0),
    imported_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, trade_date, kind, client, side, quantity, price)
);

CREATE TABLE market.deal_coverage (
    kind TEXT NOT NULL CHECK (kind IN ('bulk', 'block')),
    from_date DATE NOT NULL,
    through_date DATE NOT NULL CHECK (through_date >= from_date),
    imported_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (kind, from_date, through_date)
);

-- Net buying across the whole market, in rupees crore.
CREATE TABLE market.institutional_flows (
    trade_date DATE NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('fii', 'dii')),
    net_value DOUBLE PRECISION NOT NULL,
    imported_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (trade_date, category)
);

COMMENT ON TABLE market.deals IS 'class: S';
COMMENT ON TABLE market.deal_coverage IS 'class: S';
COMMENT ON TABLE market.institutional_flows IS 'class: S';

SELECT platform.apply_class_grants();
