# ADR 0015: Per-tenant secret encryption and key management

Status: proposed (recommendation); the key custody question is the owner's decision. Envelope
encryption implemented 2026-11-17 in `packages/security/envelope.py` (AES-256-GCM, tenant-bound context,
unwrap needs a reason and is reported). The master key is supplied by the operator; where it is kept and
backed up is still undecided.
Date: 2026-11-16

Context: Broker credentials are stored per tenant. A database leak must not expose them, and tenant
deletion must be provable even for append-only records.

Decision: **Envelope encryption.** A platform master key wraps a per-tenant data key; credentials are
encrypted with the tenant key (AEAD). Only the `tenant` service may unwrap, and each unwrap is logged with a
reason. Deleting the tenant data key crypto-shreds that tenant's ciphertext. No package other than
`packages/security` imports a crypto library (enforced by a lint test).

Key custody (needs a decision): the master key is supplied via environment or a mounted secret file
outside the database and outside backups of the database. Free path: a self-held key file with an offline
copy. Losing it makes every stored credential unrecoverable; tenants would re-enter them. Paid managed KMS
is a swappable adapter, not a requirement.

Alternatives considered: application-wide single key (one leak exposes all); Postgres `pgcrypto` (keys pass
through SQL and logs).

Consequences: Backup procedure must state that the master key is stored separately from database backups.
