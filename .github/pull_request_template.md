## What and why

<!-- One logical change. Link the plan section it implements (docs/MULTI-AGENT-PLATFORM-PLAN.md, for example "Phase 2"). -->

## Checklist

- [ ] `make lint && make typecheck && make test` pass locally
- [ ] New or changed events have versioned schemas in `backend/packages/schemas` and are listed in the event catalogue
- [ ] No secrets committed; `.env.example` updated for any new configuration
- [ ] Clock is injected; no direct system-clock calls
- [ ] New stored facts are bitemporal (`valid_time` and `known_time`)
- [ ] Any significant technical decision has an ADR in `docs/adr/`
- [ ] Checkboxes in `docs/MULTI-AGENT-PLATFORM-PLAN.md` ticked for what this change completes

## Testing

<!-- What you ran and what you saw. State anything you could not test (for example, needs a live market session). -->

## Safety (trading, risk, auth, tenancy changes only)

<!-- Which gate or limit does this touch? How does it fail closed? -->
