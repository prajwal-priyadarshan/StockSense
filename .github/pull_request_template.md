## What and why

<!-- One logical change. Link the phase doc or REMAINING-WORK.md item (for example "A-17"). -->

## Checklist

- [ ] `make lint && make typecheck && make test` pass locally
- [ ] New or changed events have versioned schemas in `backend/packages/schemas` and are listed in the event catalogue
- [ ] No secrets committed; `.env.example` updated for any new configuration
- [ ] Clock is injected; no direct system-clock calls
- [ ] New stored facts are bitemporal (`valid_time` and `known_time`)
- [ ] Any significant technical decision has an ADR in `docs/adr/`
- [ ] Phase outcome log and `REMAINING-WORK.md` updated if acceptance criteria were met

## Testing

<!-- What you ran and what you saw. State anything you could not test (for example, needs a live market session). -->

## Safety (trading, risk, auth, tenancy changes only)

<!-- Which gate or limit does this touch? How does it fail closed? -->
