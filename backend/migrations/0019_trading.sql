-- Paper trading ledger (PHASE-07, TRD §13). Every order transition, fill, risk result, kill-switch
-- change and reconciliation is stored, so any position can be explained from the ledger.
CREATE SCHEMA IF NOT EXISTS trading;

CREATE TABLE trading.proposals (
    proposal_id TEXT PRIMARY KEY,
    proposal_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    horizon INT NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0),
    limit_price DOUBLE PRECISION NOT NULL,
    notional DOUBLE PRECISION NOT NULL,
    state TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    rationale JSONB NOT NULL,
    risk_results JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_known_time TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    workflow_id TEXT,
    decided_by TEXT,
    decided_known_time TIMESTAMPTZ
);

-- At most one live proposal per (symbol, side, horizon): a repeated signal cannot double up.
CREATE UNIQUE INDEX one_live_proposal_per_key ON trading.proposals (proposal_key)
    WHERE state IN ('proposed', 'risk_checked', 'awaiting_approval', 'approved', 'submitted',
                    'partially_filled');

CREATE TABLE trading.orders (
    client_order_id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES trading.proposals (proposal_id),
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INT NOT NULL,
    limit_price DOUBLE PRECISION,
    state TEXT NOT NULL,
    filled_quantity INT NOT NULL DEFAULT 0,
    average_price DOUBLE PRECISION,
    updated_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE trading.order_transitions (
    client_order_id TEXT NOT NULL REFERENCES trading.orders (client_order_id),
    seq INT NOT NULL,
    from_state TEXT NOT NULL,
    event TEXT NOT NULL,
    to_state TEXT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (client_order_id, seq)
);

CREATE TABLE trading.fills (
    fill_id TEXT PRIMARY KEY,
    client_order_id TEXT NOT NULL REFERENCES trading.orders (client_order_id),
    quantity INT NOT NULL,
    price DOUBLE PRECISION NOT NULL,
    latency_ms DOUBLE PRECISION NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE trading.positions (
    symbol TEXT PRIMARY KEY,
    quantity INT NOT NULL,
    average_cost DOUBLE PRECISION NOT NULL,
    realised_pnl DOUBLE PRECISION NOT NULL,
    updated_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- The kill switch has one current row and an audit trail of every change.
CREATE TABLE trading.killswitch (
    id INT PRIMARY KEY CHECK (id = 1),
    active BOOLEAN NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    changed_by TEXT NOT NULL DEFAULT '',
    changed_known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO trading.killswitch (id, active) VALUES (1, FALSE);

CREATE TABLE trading.killswitch_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    active BOOLEAN NOT NULL,
    reason TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    known_time TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE trading.reconciliations (
    run_id TEXT PRIMARY KEY,
    known_time TIMESTAMPTZ NOT NULL,
    mismatches JSONB NOT NULL,
    trading_allowed BOOLEAN NOT NULL
);
