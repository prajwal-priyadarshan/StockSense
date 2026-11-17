# Runbook: suspected data leak or exposed secret

The worst-consequence incident: act first, investigate second.

**Triggers:** a credential or token appears in a log, a commit, a chat or a screenshot; one user sees
another's data (once tenancy exists); unexplained broker activity; an alert from a secret scanner.

1. **Contain (first 15 minutes).**
   - If a broker credential or token may be exposed: log out of the broker's own sessions, revoke or rotate the
     key and TOTP secret with the broker, then update the environment file.
   - If the leak may let someone place orders: activate the kill switch (`kill-switch.md`) and check the
     broker's order book for orders you did not place.
   - Rotate the gateway JWT secret (invalidates all sessions) and any LLM API key that was exposed.
2. **Preserve evidence.** Save the relevant logs and the commit or message that exposed it before changing
   anything. Do not paste the secret into the notes.
3. **Scope it.** Which secret, since when, who or what could read it, and any use of it. For a git leak, treat
   the secret as compromised even if the commit is removed: history and forks keep it.
4. **Fix.** Remove the cause (stop logging the value, fix the access path). Add a test or scanner rule so it
   cannot recur.
5. **Notify.** For a personal deployment, record it. Once other tenants exist, notify affected tenants and,
   if personal data was exposed, follow the obligations counsel identifies (verification item V16, still open).
6. **Write it up** with `incident-template.md` and file it under `ops/incidents/` (or `docs/incidents/` until
   `ops/` exists).

For cross-tenant exposure (target state): suspend the affected endpoint or tenant, run the isolation suite,
and review the audit log for the access path.

**Status:** written 2026-11-16, not yet walked through.
