# stocksense_workflows

StockSense Temporal workflows (PHASE-06): durable end-of-day and deep-analysis runs.

Location: `backend/workflows` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `activities.py` | Temporal activities: every side effect the workflows need (PHASE-06 §6.1-6.2). |
| `client.py` | Start deep-analysis runs. The workflow id is deterministic for (symbol, horizon, snapshot), so a second request for the same snapshot joins the existing run... |
| `paths.py` | Repository paths shared by the workflow activities. |
| `worker.py` | The Temporal worker: runs the workflows and activities on the `stocksense` task queue. |
| `workflows.py` | Durable workflows (PHASE-06 §6.1-6.2). A workflow only sequences activities and records its progress, so it can be replayed after a worker restart and resume... |

## Tests

From `backend/`:

```bash
uv run pytest workflows/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../docs/MULTI-AGENT-PLATFORM-PLAN.md).

Note: the integration tests need a Temporal server at `localhost:7233` (`make up`) and are skipped
otherwise, so on a bare checkout every test in this package reports as skipped.
