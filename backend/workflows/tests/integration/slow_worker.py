"""Test-only worker: the real activities, except that narration sleeps, so a test can kill the
worker in the middle of a run. Usage: slow_worker.py <address> <namespace> <seconds>."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from stocksense_workflows import activities
from stocksense_workflows.activities import (
    AnalysisRequest,
    collect_news_for_day,
    critique_report,
    pin_snapshot,
    read_belief_facts,
    refresh_daily_bars,
    run_agent,
    run_alerts_for_day,
    run_eod_for_day,
    save_analysis_report,
    skeptic_review,
)
from stocksense_workflows.activities import narrate_analysis as real_narrate
from stocksense_workflows.workflows import TASK_QUEUE, DeepAnalysisWorkflow, EodWorkflow
from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker


@activity.defn(name="narrate_analysis")
async def slow_narrate(request: AnalysisRequest, fact_texts: list[str]) -> dict[str, Any]:
    await asyncio.sleep(float(sys.argv[3]))
    return await real_narrate(request, fact_texts)


class _NoRecord:
    """The tests drive the real activities against the developer's database; their runs must not
    appear in its pipeline record."""

    def __init__(self, pool: object) -> None: ...

    async def record(self, run: object) -> None: ...


activities.PipelineRunsRepository = _NoRecord  # type: ignore[assignment,misc]


async def main() -> None:
    client = await Client.connect(sys.argv[1], namespace=sys.argv[2])
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[DeepAnalysisWorkflow, EodWorkflow],
        activities=[
            collect_news_for_day,
            critique_report,
            pin_snapshot,
            read_belief_facts,
            run_agent,
            skeptic_review,
            slow_narrate,
            refresh_daily_bars,
            run_alerts_for_day,
            run_eod_for_day,
            save_analysis_report,
        ],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
