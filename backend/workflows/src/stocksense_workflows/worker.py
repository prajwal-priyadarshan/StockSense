"""The Temporal worker: runs the workflows and activities on the `stocksense` task queue.

Usage: uv run python -m stocksense_workflows.worker
"""

from __future__ import annotations

import asyncio

from stocksense_config import Settings
from temporalio.client import Client
from temporalio.worker import Worker

from stocksense_workflows.activities import (
    collect_news_for_day,
    critique_report,
    narrate_analysis,
    pin_snapshot,
    read_belief_facts,
    refresh_daily_bars,
    run_agent,
    run_alerts_for_day,
    run_eod_for_day,
    save_analysis_report,
    skeptic_review,
)
from stocksense_workflows.workflows import TASK_QUEUE, DeepAnalysisWorkflow, EodWorkflow


async def run_worker(address: str, namespace: str) -> None:
    client = await Client.connect(address, namespace=namespace)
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
            narrate_analysis,
            refresh_daily_bars,
            run_alerts_for_day,
            run_eod_for_day,
            save_analysis_report,
        ],
    )
    await worker.run()


def main() -> None:
    settings = Settings()
    asyncio.run(run_worker(settings.temporal_address, settings.temporal_namespace))


if __name__ == "__main__":
    main()
