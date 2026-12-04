# Demo

## Prepare, once, while online

1. Run the platform normally and make sure the latest day has run (`make status`, then the dashboard).
2. Copy the database into one reserved for the demo:

```bash
backend/scripts/demo_snapshot save
```

```bash
backend/scripts/demo_snapshot restore
```

3. Rehearse against it while recording the model's replies. In `.env` set `POSTGRES_DB=stocksense_demo` and
   `LLM_RECORD_PATH=` to the full path of `backend/replay/demo/llm_calls.jsonl`, restart (`make stop`, `make run`) and
   go through the script below.

## Run offline

Add `LLM_REPLAY=true` to `.env`, restart, and start the web app (`make fe-dev`). The model is never called: a question
asked during rehearsal gets the recorded reply, and any other falls back to the plain list of facts, saying so.
Afterwards, put `.env` back.

The snapshot and recordings hold broker market data and account rows, so they are not committed. Take a fresh snapshot
close to the day of the demo, or the screens will warn that the data is old.

## Script (5 minutes)

| Step | Show | Say |
|---|---|---|
| 1 | Dashboard: 50 stocks, agent dots, the "Agents disagree" list | Each dot is one agent's view; disagreement is listed, not hidden |
| 2 | Open a stock: price chart with ranges, belief table, agent cards, evidence | Every item has a source; "no edge" says why |
| 3 | "Run deep analysis": agents finish one by one, then report and Skeptic | The agents produce evidence, code makes the numbers |
| 4 | Chat: "what does the technical agent say about TCS", then "should I buy it?" | The answer cites its facts; it never gives a trade call |
| 5 | Track record: reliability diagram, trust over time | The Auditor keeps everyone honest, including about failure |
| 6 | [`RESULTS.md`](RESULTS.md) | The agents did not beat a volatility baseline; here is how we know |

The plan's original steps 1 and 4 quote a company announcement ("why is the news agent negative?"). That needs a news
feed to be configured and documents collected ([`DATA-SOURCES.md`](DATA-SOURCES.md)); until then show the technical
agent instead. If no stock has agents disagreeing on the day, say so: it is a real answer.

A stock with an unadjusted split or bonus shows a very wide range and says why. Open a different one for step 2
unless you want to talk about that.

Tip: a deep analysis is stored once per stock, horizon and day. To show agents finishing live, pick a stock not yet
analysed that day.
