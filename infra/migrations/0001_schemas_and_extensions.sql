-- Schemas and extensions (PHASE-01 §6.8.2, §6.8.4).
-- ADR-0002: TimescaleDB Community Edition and pgvector are both fine for this self-hosted,
-- non-resold, personal-use deployment.

CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS ledger;
CREATE SCHEMA IF NOT EXISTS market;
CREATE SCHEMA IF NOT EXISTS projection;
CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS trading;
CREATE SCHEMA IF NOT EXISTS docs;
