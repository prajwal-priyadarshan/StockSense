"""Test-only worker: the real activities, except that narration sleeps, so a test can kill the
worker in the middle of a run. Usage: slow_worker.py <address> <namespace> <seconds>."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from stocksense_workflows.activities import (
    AnalysisRequest,
    gather_belief_facts,
    refresh_daily_bars,
    run_eod_for_day,
    save_analysis_report,
)
from stocksense_workflows.activities import narrate_analysis as real_narrate
from stocksense_workflows.trading import TradeProposalWorkflow
from stocksense_workflows.trading_activities import (
    trade_finish_without_approval,
    trade_mark_approved,
    trade_request_approval,
    trade_submit,
)
from stocksense_workflows.workflows import TASK_QUEUE, DeepAnalysisWorkflow, EodWorkflow
from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker


@activity.defn(name="narrate_analysis")
async def slow_narrate(request: AnalysisRequest, fact_texts: list[str]) -> dict[str, Any]:
    await asyncio.sleep(float(sys.argv[3]))
    return await real_narrate(request, fact_texts)


async def main() -> None:
    client = await Client.connect(sys.argv[1], namespace=sys.argv[2])
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[DeepAnalysisWorkflow, EodWorkflow, TradeProposalWorkflow],
        activities=[
            gather_belief_facts,
            slow_narrate,
            refresh_daily_bars,
            run_eod_for_day,
            save_analysis_report,
            trade_request_approval,
            trade_finish_without_approval,
            trade_mark_approved,
            trade_submit,
        ],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
