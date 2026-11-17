"""The Temporal worker: runs the workflows and activities on the `stocksense` task queue.

Usage: uv run python -m stocksense_workflows.worker
"""

from __future__ import annotations

import asyncio

from stocksense_config import Settings
from temporalio.client import Client
from temporalio.worker import Worker

from stocksense_workflows.activities import (
    gather_belief_facts,
    narrate_analysis,
    propose_trades_for_day,
    refresh_daily_bars,
    run_eod_for_day,
    save_analysis_report,
)
from stocksense_workflows.trading import TradeProposalWorkflow
from stocksense_workflows.trading_activities import (
    trade_finish_without_approval,
    trade_mark_approved,
    trade_request_approval,
    trade_submit,
)
from stocksense_workflows.workflows import TASK_QUEUE, DeepAnalysisWorkflow, EodWorkflow


async def run_worker(address: str, namespace: str) -> None:
    client = await Client.connect(address, namespace=namespace)
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[DeepAnalysisWorkflow, EodWorkflow, TradeProposalWorkflow],
        activities=[
            gather_belief_facts,
            narrate_analysis,
            propose_trades_for_day,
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


def main() -> None:
    settings = Settings()
    asyncio.run(run_worker(settings.temporal_address, settings.temporal_namespace))


if __name__ == "__main__":
    main()
