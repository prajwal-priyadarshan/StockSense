# ADR 0023: StockSense is a multi-agent stock analysis platform

Status: accepted
Date: 2026-12-03

Context: The project had grown toward three products at once: an analysis tool, a paper and live
trading system, and a multi-tenant service. The trading path never proposed a trade (no belief cleared
its entry threshold), the multi-tenant launch is blocked by legal questions, and the analysis itself,
which is the point of the project, was the least finished part. The owner decided on 2026-12-03 that
StockSense is a multi-agent stock analysis platform for NSE stocks.

Decision:

- StockSense analyses and explains. It gives no buy or sell calls and places no orders. The trading
  package, routes, workflow, scripts and pages are removed. The `trading.*` tables and their migrations
  stay, unused, because applied migrations are never rewritten.
- One user. Login and the account code stay and run as a single workspace.
- Six analyst agents (technical, quant, regime, news and filings, fundamental, flow) produce evidence,
  never probabilities. A Skeptic challenges it, the belief engine combines it weighted by each agent's
  track record, a narrator explains it with citations, and the auditor scores outcomes.
- Redpanda, Redis and Temporal stay: they carry evidence between agents and run multi-agent analyses
  durably and in parallel.
- Free services only: Angel One for market data, the Groq free tier for the LLM, public feeds for news.

Consequences: ADR 0022 (live order broker path) is superseded. The plan and its file-level cleanup and
build steps are in `docs/MULTI-AGENT-PLATFORM-PLAN.md`. The previous gap register moved to
`docs/archive/REMAINING-WORK.md` as history.
