from datetime import date

from stocksense_agents.proposal_sanity import check_proposal_sanity
from stocksense_trading.policy import PolicyProposal, TradingPolicy

POLICY = TradingPolicy()
ISSUE_DATE = date(2026, 10, 6)


def _proposal(side: str = "buy") -> PolicyProposal:
    return PolicyProposal(
        proposal_key="INFY|buy|5",
        symbol="INFY",
        side=side,
        horizon=5,
        quantity=10,
        limit_price=1500.0,
        notional=15_000.0,
        rationale={"belief_issue_date": ISSUE_DATE.isoformat()},
    )


def _belief(issue_date: date, rerate: float = 0.6, derate: float = 0.1, no_edge: bool = False):
    return {
        "issue_date": issue_date,
        "probabilities": {"rerate": rerate, "range": 1 - rerate - derate, "derate": derate},
        "no_edge": no_edge,
    }


def test_a_fresh_consistent_belief_passes_with_no_challenges() -> None:
    challenges = check_proposal_sanity(
        _proposal("buy"),
        POLICY,
        current_belief=_belief(ISSUE_DATE, rerate=0.6),
        as_of=ISSUE_DATE,
    )
    assert challenges == []


def test_a_proposal_created_from_an_already_stale_belief_is_blocked() -> None:
    old_proposal = _proposal("buy")
    challenges = check_proposal_sanity(
        old_proposal,
        POLICY,
        current_belief=_belief(ISSUE_DATE),
        as_of=ISSUE_DATE.replace(day=ISSUE_DATE.day + 10),
    )
    assert any(c.check == "proposal_sanity_stale_at_creation" for c in challenges)


def test_no_current_belief_at_all_is_blocked() -> None:
    challenges = check_proposal_sanity(
        _proposal("buy"), POLICY, current_belief=None, as_of=ISSUE_DATE
    )
    assert [c.check for c in challenges] == ["proposal_sanity_no_current_belief"]


def test_the_current_belief_having_gone_stale_is_blocked() -> None:
    later = ISSUE_DATE.replace(day=ISSUE_DATE.day + 10)
    challenges = check_proposal_sanity(
        _proposal("buy"),
        POLICY,
        current_belief=_belief(ISSUE_DATE),  # belief itself was never refreshed
        as_of=later,
    )
    checks = [c.check for c in challenges]
    assert "proposal_sanity_current_belief_stale" in checks


def test_the_current_belief_having_turned_no_edge_is_blocked() -> None:
    challenges = check_proposal_sanity(
        _proposal("buy"),
        POLICY,
        current_belief=_belief(ISSUE_DATE, no_edge=True),
        as_of=ISSUE_DATE,
    )
    assert any(c.check == "proposal_sanity_now_no_edge" for c in challenges)


def test_a_buy_proposal_no_longer_supported_by_rerate_probability_is_blocked() -> None:
    challenges = check_proposal_sanity(
        _proposal("buy"),
        POLICY,
        current_belief=_belief(ISSUE_DATE, rerate=0.1),  # well under the policy's threshold
        as_of=ISSUE_DATE,
    )
    assert any(c.check == "proposal_sanity_belief_no_longer_supports_buy" for c in challenges)


def test_a_sell_proposal_no_longer_supported_by_derate_probability_is_blocked() -> None:
    challenges = check_proposal_sanity(
        _proposal("sell"),
        POLICY,
        current_belief=_belief(ISSUE_DATE, derate=0.05),  # under min_derate_probability_to_exit
        as_of=ISSUE_DATE,
    )
    assert any(c.check == "proposal_sanity_belief_no_longer_supports_sell" for c in challenges)


def test_a_sell_proposal_is_not_checked_against_the_rerate_threshold() -> None:
    challenges = check_proposal_sanity(
        _proposal("sell"),
        POLICY,
        current_belief=_belief(ISSUE_DATE, rerate=0.0, derate=0.9),
        as_of=ISSUE_DATE,
    )
    assert challenges == []


def test_a_missing_belief_issue_date_in_the_rationale_is_not_treated_as_stale() -> None:
    proposal = PolicyProposal(
        proposal_key="INFY|buy|5",
        symbol="INFY",
        side="buy",
        horizon=5,
        quantity=10,
        limit_price=1500.0,
        notional=15_000.0,
        rationale={},
    )
    challenges = check_proposal_sanity(
        proposal, POLICY, current_belief=_belief(ISSUE_DATE), as_of=ISSUE_DATE
    )
    assert all(c.check != "proposal_sanity_stale_at_creation" for c in challenges)
