"""The trade-proposal workflow (PHASE-07 §6.2). It waits for a human decision, then submits.

It does not place a trade on its own. It waits for an `approve` signal, and an unanswered proposal
expires at its deadline and is never executed later. Each step is an activity from
`trading_activities`, imported through the passthrough so the workflow sandbox stays clean.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from stocksense_trading.state import State

    from stocksense_workflows.trading_activities import (
        ProposalRef,
        trade_finish_without_approval,
        trade_mark_approved,
        trade_request_approval,
        trade_submit,
    )

RETRY = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=5)
SHORT = timedelta(seconds=30)


@workflow.defn(name="TradeProposalWorkflow")
class TradeProposalWorkflow:
    def __init__(self) -> None:
        self._decision: tuple[str, str] | None = None

    @workflow.signal
    def approve(self, by: str) -> None:
        if self._decision is None:
            self._decision = ("approve", by)

    @workflow.signal
    def reject(self, by: str) -> None:
        if self._decision is None:
            self._decision = ("reject", by)

    @workflow.run
    async def run(self, ref: ProposalRef) -> dict[str, Any]:
        await workflow.execute_activity(
            trade_request_approval,
            ref,
            start_to_close_timeout=SHORT,
            retry_policy=RETRY,
        )
        try:
            await workflow.wait_condition(
                lambda: self._decision is not None,
                timeout=timedelta(seconds=ref.ttl_seconds),
            )
        except TimeoutError:
            outcome = await workflow.execute_activity(
                trade_finish_without_approval,
                args=[ref, State.EXPIRED.value, "timeout"],
                start_to_close_timeout=SHORT,
                retry_policy=RETRY,
            )
            return {"proposal_id": ref.proposal_id, "state": outcome}

        decision, by = self._decision or ("reject", "")
        if decision == "reject":
            outcome = await workflow.execute_activity(
                trade_finish_without_approval,
                args=[ref, State.REJECTED.value, by],
                start_to_close_timeout=SHORT,
                retry_policy=RETRY,
            )
            return {"proposal_id": ref.proposal_id, "state": outcome}

        await workflow.execute_activity(
            trade_mark_approved,
            args=[ref, by],
            start_to_close_timeout=SHORT,
            retry_policy=RETRY,
        )
        state = await workflow.execute_activity(
            trade_submit,
            ref,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY,
        )
        return {"proposal_id": ref.proposal_id, "state": state, "approved_by": by}
