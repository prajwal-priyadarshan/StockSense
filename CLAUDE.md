# StockSense-AI: instructions for Claude

## Git workflow

- Commit changes frequently: after each logical unit of work (a feature step, a bug fix, a refactor, a docs update), not in one big batch at the end.
- Keep each commit small and focused, with a clear conventional-style message (`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`, `test:`).
- Run the relevant tests or lint before committing when practical. Do not commit secrets or `.env` files.
- Push to GitHub regularly (after every few commits, and at the end of each work session) so work is never only local.
- Work on a feature branch, never commit directly to `main`.
