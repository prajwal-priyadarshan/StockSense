# ADR 0014: Authentication and session design

Status: proposed (recommendation). Implemented 2026-11-17 in `packages/security` and the gateway: Argon2id,
HS256 access tokens with `kid` rotation and an injected clock, opaque hashed refresh tokens, per-request
tenant context from the token, role checks. Not yet: refresh rotation and revocation (tenant service),
registration and login by email.
Date: 2026-11-16

Context: Login today compares one shared password and signs a JWT for a fixed user. Multi-user needs real
credentials, revocable sessions and tenant switching.

Decision:
- Passwords hashed with **Argon2id**, parameters documented and revisited yearly.
- **Access JWT**, short-lived (suggested 15 minutes), with `sub`, `tid`, `role`, `scope`, `jti`, `exp`; the
  signing key id (`kid`) is in the header and keys rotate with an overlap window.
- **Opaque refresh tokens**, stored hashed, rotated on every use, revocable per session. Reuse of a rotated
  token revokes the session.
- **Tenant switching** is a token exchange that verifies membership server-side; a client header is never trusted.
- Dev-only default secrets are removed; startup fails outside `local` if secrets are unset.

Alternatives considered:
- Server-side sessions only: simple revocation, but every WebSocket and service call needs a session lookup.
- A hosted identity provider: less code, but adds a third-party dependency and a possible recurring cost.

Consequences: Revocation is bounded by the access-token lifetime. All crypto lives in `packages/security`.
