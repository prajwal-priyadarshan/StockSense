# StockSense documents

Start with the [project README](../README.md).

## The platform as built

| File | Contents |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Flow, belief rule, Skeptic, parts, rules the code holds to |
| [`AGENTS.md`](AGENTS.md) | Each agent: inputs, evidence, failure modes, measured accuracy |
| [`RESULTS.md`](RESULTS.md) | The evaluation and its limits |
| [`DEMO.md`](DEMO.md) | Offline demo and the five-minute script |
| [`MULTI-AGENT-PLATFORM-PLAN.md`](MULTI-AGENT-PLATFORM-PLAN.md) | The build plan, phase by phase, with what is still open |
| [`API.md`](API.md) | HTTP API (generated) |
| [`DATA-SOURCES.md`](DATA-SOURCES.md) | News feeds, results and deal files |
| [`UI-SPEC.md`](UI-SPEC.md), [`conventions.md`](conventions.md) | Interface and code conventions |
| [`adr/`](adr/), [`research/`](research/), [`runbooks/`](runbooks/) | Decisions, background, what to do when something breaks |

## Earlier design

Written for a wider product that included trading. Kept for reference; where it differs from the files above, the
files above are right ([ADR 0023](adr/0023-multi-agent-platform-scope.md)).

[`PRD.md`](PRD.md), [`TRD.md`](TRD.md), [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md), `PHASE-00` to `PHASE-06`,
and [`archive/`](archive/), including the first [`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md).

## Words used

| Term | Meaning |
|---|---|
| Evidence item | A sourced finding about a stock on a day, with a key and a half-life |
| Belief | Per stock and horizon: probabilities of re-rating, range-bound and de-rating |
| No edge | The evidence does not justify moving from the usual odds, and the screen says why |
| Trust | How much an agent's evidence counts, fitted from its past record |
| Calibration | Whether stated chances match how often things happened |
| Brier score | Squared error of probability forecasts; lower is better |

Not investment advice.
