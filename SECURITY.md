# Security Policy

StockSense is a personal research project at pre-alpha stage. It is not deployed for third parties.
It can hold broker credentials and, in later phases, place orders, so security reports are taken seriously.

## Reporting a vulnerability

Do **not** open a public issue for a security problem.

Use GitHub's private reporting: the repository's **Security** tab, then **Report a vulnerability**.
Include what you found, how to reproduce it, and what it could affect. Remove real credentials,
tokens and account identifiers from anything you attach.

## Response targets

| Step | Target |
|---|---|
| Acknowledge the report | 7 days |
| First assessment (accepted, needs more information, or declined, with reasons) | 14 days |
| Fix or mitigation for a confirmed high-severity issue | 30 days |

These are best-effort targets for a single-maintainer project, not a contractual commitment.

## Scope

In scope: this repository's code, configuration and Docker/Compose files, including authentication,
secret handling, the order path, the risk limits and the kill switch.

Out of scope: vulnerabilities in third-party services (the broker, exchanges, LLM providers) and in
upstream dependencies, which should be reported to their maintainers.

## If you find a leaked secret

If a broker key, token or password appears in the history or in a log, treat it as compromised:
rotate it with the provider first, then report it here.

## Handling secrets

- Never commit `.env`; only `.env.example` is tracked.
- `detect-secrets` runs in pre-commit (see `CONTRIBUTING.md`).
