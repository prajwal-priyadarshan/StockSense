"""The Skeptic's proposal sanity check (PHASE-05 §6.5.1, PHASE-07 §15 handoff: "the Skeptic
`proposal_sanity` stub to implement fully").

Risk Warden (`stocksense_trading.risk`) already checks regulatory/exposure limits and a
snapshot's own internal consistency (`belief_consistency`: does the belief attached to the
proposal *at the moment it is checked* support this side). This check answers a different
question: a proposal can sit `awaiting_approval` for a while (TRD: an unanswered proposal
expires, but within that window it is still live) - has the belief that originally justified it
changed, gone stale, or turned no-edge *since the proposal was created*? Approving on the
strength of a belief that no longer applies is the failure mode this guards against.

Like every other Skeptic check, this can only downweight, widen or block - never raise
confidence - and the belief engine enforces that (`stocksense_belief`). In practice every
challenge here is a block: there is no sensible "partial" sanity for a proposal.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from stocksense_trading.policy import PolicyProposal, TradingPolicy

from stocksense_agents.skeptic import STALE_CALENDAR_DAYS, Challenge


def check_proposal_sanity(
    proposal: PolicyProposal,
    policy: TradingPolicy,
    *,
    current_belief: Mapping[str, Any] | None,
    as_of: date,
) -> list[Challenge]:
    """`current_belief` is the latest belief for `(proposal.symbol, proposal.horizon)`, fetched
    fresh at check time - not the belief recorded in `proposal.rationale`, which is a snapshot
    from whenever the proposal was created. `None` means no belief exists at all for that key
    any more, which is itself a reason to block."""
    challenges: list[Challenge] = []

    recorded_issue_date = _parse_date(proposal.rationale.get("belief_issue_date"))
    if recorded_issue_date is not None and (as_of - recorded_issue_date).days > STALE_CALENDAR_DAYS:
        challenges.append(Challenge("proposal_sanity_stale_at_creation", "block", (), 1.0))

    if current_belief is None:
        challenges.append(Challenge("proposal_sanity_no_current_belief", "block", (), 1.0))
        return challenges

    current_issue_date = current_belief.get("issue_date")
    if (
        isinstance(current_issue_date, date)
        and (as_of - current_issue_date).days > STALE_CALENDAR_DAYS
    ):
        challenges.append(Challenge("proposal_sanity_current_belief_stale", "block", (), 1.0))

    if current_belief.get("no_edge"):
        challenges.append(Challenge("proposal_sanity_now_no_edge", "block", (), 1.0))

    probabilities = current_belief.get("probabilities")
    if isinstance(probabilities, Mapping):
        if (
            proposal.side == "buy"
            and probabilities.get("rerate", 0.0) < policy.min_rerate_probability
        ):
            challenges.append(
                Challenge("proposal_sanity_belief_no_longer_supports_buy", "block", (), 1.0)
            )
        if (
            proposal.side == "sell"
            and probabilities.get("derate", 0.0) < policy.min_derate_probability_to_exit
        ):
            challenges.append(
                Challenge("proposal_sanity_belief_no_longer_supports_sell", "block", (), 1.0)
            )

    return challenges


def _parse_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None
