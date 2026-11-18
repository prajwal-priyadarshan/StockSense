import math
import random
from datetime import UTC, datetime, time

import pytest
from stocksense_trading.killswitch import KillSwitch
from stocksense_trading.oms import OrderBook
from stocksense_trading.policy import TradingPolicy, propose
from stocksense_trading.positions import Position, portfolio_pnl
from stocksense_trading.reconcile import reconcile, trading_allowed
from stocksense_trading.risk import (
    PortfolioContext,
    Proposal,
    RiskLimits,
    approved,
    evaluate_all,
)
from stocksense_trading.simbroker import Market, SimBroker
from stocksense_trading.state import Event, InvalidTransition, State, allowed_events, transition

NOON = time(12, 0)
AT = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)
MARKET = Market(
    last_price=100.0,
    average_volume=1_000_000,
    lot_size=1,
    tick_size=0.05,
    band_low=90.0,
    band_high=110.0,
    session_time=NOON,
)


# --- state machine -----------------------------------------------------------------


def test_the_happy_path_walks_the_table_in_order() -> None:
    state = State.PROPOSED
    for event in [
        Event.RISK_PASSED,
        Event.APPROVAL_REQUESTED,
        Event.APPROVE,
        Event.BROKER_ACCEPTED,
        Event.FULL_FILL,
        Event.RECONCILED,
    ]:
        state = transition(state, event)
    assert state is State.RECONCILED


def test_an_event_the_state_does_not_allow_raises() -> None:
    with pytest.raises(InvalidTransition):
        transition(State.PROPOSED, Event.APPROVE)
    assert Event.APPROVE not in allowed_events(State.PROPOSED)


def test_no_order_reaches_submitted_without_passing_through_approved() -> None:
    """Property: over many random event sequences, every path into SUBMITTED comes from APPROVED."""
    rng = random.Random(11)
    for _ in range(3000):
        state = State.PROPOSED
        previous = state
        for _ in range(12):
            candidates = sorted(allowed_events(state), key=lambda e: e.value)
            if not candidates:
                break
            event = rng.choice(candidates)
            previous, state = state, transition(state, event)
            if state is State.SUBMITTED:
                assert previous is State.APPROVED


def test_the_order_book_refuses_to_submit_an_unapproved_order() -> None:
    book = OrderBook()
    order = book.create(proposal_id="p1", symbol="INFY", side="buy", quantity=10, limit_price=None)
    with pytest.raises(InvalidTransition, match="approved"):
        book.submit(
            order.client_order_id,
            kill_switch=KillSwitch(),
            broker=SimBroker(),
            market=MARKET,
        )


def test_creating_the_same_proposal_twice_returns_the_same_order() -> None:
    book = OrderBook()
    a = book.create(proposal_id="p1", symbol="INFY", side="buy", quantity=10, limit_price=None)
    b = book.create(proposal_id="p1", symbol="INFY", side="buy", quantity=10, limit_price=None)
    assert a is b and len(book.orders()) == 1


# --- risk warden -------------------------------------------------------------------


def _proposal(**overrides: object) -> Proposal:
    base: dict[str, object] = {
        "symbol": "INFY",
        "side": "buy",
        "quantity": 10,
        "limit_price": 100.0,
        "last_price": 100.0,
        "notional": 1_000.0,
        "sector": "IT",
        "session_time": NOON,
        "in_fo_ban": False,
        "circuit_low": 80.0,
        "circuit_high": 120.0,
        "average_volume": 1_000_000.0,
        "lot_size": 1,
        "belief_actionable": True,
        "belief_scenario": "rerate",
    }
    base.update(overrides)
    return Proposal(**base)  # type: ignore[arg-type]


def _failed(results: list[object]) -> set[str]:
    return {r.rule for r in results if not r.passed}  # type: ignore[attr-defined]


def test_a_clean_proposal_passes_every_rule() -> None:
    # A diversified book: the new IT order is a tiny share of gross exposure.
    book = PortfolioContext(position_values={"HDFC": 500_000.0}, sector_values={"BANK": 500_000.0})
    results = evaluate_all(_proposal(), book)
    assert approved(results), _failed(results)
    assert len(results) == 14


@pytest.mark.parametrize(
    ("overrides", "context", "rule"),
    [
        ({"notional": 300_000.0}, PortfolioContext(), "max_position_value"),
        ({"notional": 2_000_000.0}, PortfolioContext(), "max_gross_exposure"),
        (
            {"sector": "BANK", "notional": 900.0},
            PortfolioContext(sector_values={"BANK": 999_000.0}),
            "max_sector_exposure",
        ),
        ({}, PortfolioContext(daily_pnl=-30_000.0), "daily_loss"),
        ({}, PortfolioContext(orders_last_minute=10), "order_rate"),
        ({"in_fo_ban": True}, PortfolioContext(), "fo_ban"),
        ({"last_price": 100.0, "circuit_high": 101.0}, PortfolioContext(), "circuit_proximity"),
        ({"quantity": 100_000}, PortfolioContext(), "liquidity"),
        ({"session_time": time(9, 0)}, PortfolioContext(), "market_status"),
        ({"limit_price": 130.0}, PortfolioContext(), "price_band"),
        ({}, PortfolioContext(recent_duplicates=1), "duplicate_detection"),
        ({"belief_actionable": False}, PortfolioContext(), "belief_consistency"),
    ],
)
def test_each_rule_has_a_failing_case_that_names_the_rule(
    overrides: dict[str, object], context: PortfolioContext, rule: str
) -> None:
    results = evaluate_all(_proposal(**overrides), context)
    assert rule in _failed(results)
    assert not approved(results)


def test_every_rule_is_recorded_even_when_an_early_one_fails() -> None:
    results = evaluate_all(_proposal(in_fo_ban=True), PortfolioContext(daily_pnl=-99_999.0))
    assert len(results) == 14  # no short-circuit: the audit shows every outcome
    assert {"fo_ban", "daily_loss"} <= _failed(results)


def test_a_failing_result_carries_its_observed_value_and_limit() -> None:
    result = next(
        r for r in evaluate_all(_proposal(in_fo_ban=True), PortfolioContext()) if r.rule == "fo_ban"
    )
    assert result.observed is True and result.limit is False and "ban" in result.message


# --- simulated broker --------------------------------------------------------------


def test_a_lot_size_violation_is_rejected_with_the_reason() -> None:
    market = Market(**{**MARKET.__dict__, "lot_size": 25})
    response = SimBroker().place_order(side="buy", quantity=10, limit_price=None, market=market)
    assert response.status == "rejected" and "lot size" in response.reason


def test_a_tick_size_violation_and_a_price_band_violation_are_rejected() -> None:
    broker = SimBroker()
    tick = broker.place_order(side="buy", quantity=1, limit_price=100.02, market=MARKET)
    band = broker.place_order(side="buy", quantity=1, limit_price=150.0, market=MARKET)
    assert tick.status == "rejected" and "tick size" in tick.reason
    assert band.status == "rejected" and "price band" in band.reason


def test_an_order_outside_the_session_is_rejected() -> None:
    market = Market(**{**MARKET.__dict__, "session_time": time(16, 0)})
    response = SimBroker().place_order(side="buy", quantity=1, limit_price=None, market=market)
    assert response.status == "rejected" and "session" in response.reason


def test_buys_pay_more_and_sells_receive_less_than_the_reference_price() -> None:
    broker = SimBroker()
    buy = broker.place_order(side="buy", quantity=100, limit_price=None, market=MARKET)
    sell = broker.place_order(side="sell", quantity=100, limit_price=None, market=MARKET)
    assert buy.average_price is not None and buy.average_price > 100.0
    assert sell.average_price is not None and sell.average_price < 100.0


def test_a_limit_that_has_not_crossed_stays_open_and_fills_nothing() -> None:
    response = SimBroker().place_order(side="buy", quantity=10, limit_price=95.0, market=MARKET)
    assert response.status == "open" and response.filled_quantity == 0


def test_a_large_order_is_partially_filled_at_the_volume_cap() -> None:
    market = Market(**{**MARKET.__dict__, "average_volume": 100_000})
    response = SimBroker(max_participation_pct=2.0).place_order(
        side="buy", quantity=10_000, limit_price=None, market=market
    )
    assert response.status == "partially_filled"
    assert response.filled_quantity == 2_000


# --- positions and P&L ---------------------------------------------------------------


def test_average_cost_and_realised_pnl_match_a_hand_calculation() -> None:
    p = Position("INFY").apply_fill(100, 100.0).apply_fill(100, 110.0)
    assert p.quantity == 200 and p.average_cost == pytest.approx(105.0)
    p = p.apply_fill(-50, 120.0)  # realise 50 * (120 - 105) = 750
    assert p.quantity == 150 and p.realised_pnl == pytest.approx(750.0)
    assert p.unrealised_pnl(115.0) == pytest.approx(150 * (115.0 - 105.0))


def test_closing_the_whole_position_realises_everything_and_flat_has_no_cost() -> None:
    p = Position("INFY").apply_fill(10, 100.0).apply_fill(-10, 90.0)
    assert p.quantity == 0 and p.average_cost == 0.0
    assert p.realised_pnl == pytest.approx(-100.0)


def test_a_fill_that_flips_the_position_opens_the_rest_at_the_fill_price() -> None:
    p = Position("INFY").apply_fill(10, 100.0).apply_fill(-15, 110.0)
    assert p.quantity == -5 and p.average_cost == pytest.approx(110.0)
    assert p.realised_pnl == pytest.approx(100.0)


def test_portfolio_pnl_sums_realised_and_unrealised() -> None:
    a = Position("A").apply_fill(10, 100.0).apply_fill(-10, 110.0)
    b = Position("B").apply_fill(5, 200.0)
    realised, unrealised = portfolio_pnl([a, b], {"B": 210.0})
    assert realised == pytest.approx(100.0) and unrealised == pytest.approx(50.0)


# --- kill switch -------------------------------------------------------------------


def test_activating_the_kill_switch_needs_a_fresh_reauthentication() -> None:
    with pytest.raises(PermissionError):
        KillSwitch().activate(reason="manual", by="me", at=AT, reauthenticated=False)
    on = KillSwitch().activate(reason="manual", by="me", at=AT, reauthenticated=True)
    assert on.active and on.blocks_submission()


def test_a_daily_loss_breach_switches_it_on_without_a_person() -> None:
    off = KillSwitch()
    assert off.auto_activate_on_loss(daily_pnl=-10_000, limit=25_000, at=AT) is off
    on = off.auto_activate_on_loss(daily_pnl=-30_000, limit=25_000, at=AT)
    assert on.active and on.changed_by == "system"


def test_with_the_kill_switch_on_an_approved_order_is_cancelled_not_sent() -> None:
    book = OrderBook()
    order = book.create(proposal_id="p2", symbol="INFY", side="buy", quantity=10, limit_price=None)
    for event in (Event.RISK_PASSED, Event.APPROVAL_REQUESTED, Event.APPROVE):
        book.apply(order.client_order_id, event)
    killed = KillSwitch().activate(reason="x", by="me", at=AT, reauthenticated=True)
    result = book.submit(
        order.client_order_id, kill_switch=killed, broker=SimBroker(), market=MARKET
    )
    assert result.state is State.CANCELLED


def test_the_kill_switch_cancels_resting_orders_too() -> None:
    book = OrderBook()
    order = book.create(proposal_id="p3", symbol="INFY", side="buy", quantity=10, limit_price=95.0)
    for event in (Event.RISK_PASSED, Event.APPROVAL_REQUESTED, Event.APPROVE):
        book.apply(order.client_order_id, event)
    book.submit(order.client_order_id, kill_switch=KillSwitch(), broker=SimBroker(), market=MARKET)
    assert book.get(order.client_order_id).state is State.SUBMITTED  # type: ignore[union-attr]
    killed = KillSwitch().activate(reason="x", by="me", at=AT, reauthenticated=True)
    cancelled = book.cancel_open(killed)
    assert [o.state for o in cancelled] == [State.CANCELLED]


# --- reconciliation ----------------------------------------------------------------


def test_matching_books_reconcile_with_no_mismatch() -> None:
    mismatches = reconcile({"o1": ("filled", 10)}, {"o1": ("filled", 10)}, {"A": 10}, {"A": 10})
    assert mismatches == [] and trading_allowed(mismatches)


def test_an_injected_quantity_mismatch_is_detected_and_pauses_trading() -> None:
    mismatches = reconcile({"o1": ("filled", 10)}, {"o1": ("filled", 9)}, {"A": 10}, {"A": 9})
    kinds = {m.kind for m in mismatches}
    assert {"order_quantity", "position"} <= kinds
    assert not trading_allowed(mismatches)


def test_an_order_the_broker_does_not_know_about_is_a_mismatch() -> None:
    mismatches = reconcile({"o1": ("submitted", 0)}, {}, {}, {})
    assert [m.kind for m in mismatches] == ["missing_order"]


# --- policy ------------------------------------------------------------------------


def _belief(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "symbol": "INFY",
        "horizon": 5,
        "issue_date": "2026-10-06",
        "probabilities": {"rerate": 0.62, "range": 0.26, "derate": 0.12},
        "total_weight": 1.5,
        "no_edge": False,
        "challenges": [],
        "top_keys": [["technical.breakout_20d:strong", 0.9]],
    }
    base.update(overrides)
    return base


QUANTILES = {0.1: -0.05, 0.5: 0.0, 0.9: 0.05}


def test_a_likely_rerate_proposes_a_buy_sized_to_the_risk_budget() -> None:
    proposal = propose(
        policy=TradingPolicy(),
        belief=_belief(),
        quantiles=QUANTILES,
        last_price=100.0,
        lot_size=1,
        holding=0,
    )
    assert proposal is not None and proposal.side == "buy"
    per_share = 100.0 * (1 - math.exp(-0.05))
    expected = math.floor(5_000.0 / per_share)
    assert proposal.quantity == expected
    assert proposal.notional <= TradingPolicy().max_notional_per_trade
    assert proposal.proposal_key == "INFY|buy|5"


def test_quantity_is_a_whole_number_of_lots() -> None:
    proposal = propose(
        policy=TradingPolicy(),
        belief=_belief(),
        quantiles=QUANTILES,
        last_price=100.0,
        lot_size=25,
        holding=0,
    )
    assert proposal is not None and proposal.quantity % 25 == 0


@pytest.mark.parametrize(
    "belief",
    [
        _belief(no_edge=True),
        _belief(challenges=["concentration (downweight)", "look_ahead (block)"]),
        _belief(total_weight=0.1),
        _belief(probabilities={"rerate": 0.4, "range": 0.4, "derate": 0.2}),
        _belief(horizon=1),
    ],
)
def test_a_belief_that_fails_a_gate_proposes_nothing(belief: dict[str, object]) -> None:
    assert (
        propose(
            policy=TradingPolicy(),
            belief=belief,
            quantiles=QUANTILES,
            last_price=100.0,
            lot_size=1,
            holding=0,
        )
        is None
    )


def test_a_held_position_is_sold_when_derating_becomes_likely() -> None:
    belief = _belief(probabilities={"rerate": 0.1, "range": 0.4, "derate": 0.5})
    proposal = propose(
        policy=TradingPolicy(),
        belief=belief,
        quantiles=QUANTILES,
        last_price=100.0,
        lot_size=1,
        holding=40,
    )
    assert proposal is not None and proposal.side == "sell" and proposal.quantity == 40


def test_the_policy_version_is_recorded_on_every_proposal() -> None:
    proposal = propose(
        policy=TradingPolicy(),
        belief=_belief(),
        quantiles=QUANTILES,
        last_price=100.0,
        lot_size=1,
        holding=0,
    )
    assert proposal is not None and proposal.rationale["policy"] == "policy-v1"
    assert (
        proposal.rationale["expected_range_80"][0]
        < 100.0
        < proposal.rationale["expected_range_80"][1]
    )


def test_the_default_limits_are_the_ones_the_policy_was_written_against() -> None:
    assert RiskLimits().max_daily_loss == 25_000.0


def test_failed_rules_are_counted_by_rule_name() -> None:
    from stocksense_observability.metrics import REGISTRY

    def count(rule: str) -> float:
        return REGISTRY.get_sample_value("stocksense_risk_rejections_total", {"rule": rule}) or 0.0

    ban_before, size_before = count("fo_ban"), count("max_position_value")
    evaluate_all(_proposal(in_fo_ban=True), PortfolioContext(daily_pnl=-99_999.0))
    assert count("fo_ban") == ban_before + 1
    assert count("daily_loss") >= 1
    assert count("max_position_value") == size_before  # a passing rule is not counted


# --- tenant policy, platform switch, per-tenant limits (H-02 to H-05) ---------------


def test_a_workspace_with_trading_off_or_a_platform_halt_is_rejected() -> None:
    from stocksense_trading.risk import platform_kill_switch, tenant_trading_enabled

    off = PortfolioContext(trading_enabled=False)
    assert not tenant_trading_enabled(_proposal(), off, RiskLimits()).passed
    assert tenant_trading_enabled(_proposal(), PortfolioContext(), RiskLimits()).passed

    halted = PortfolioContext(platform_halted=True, platform_halt_reason="broker outage")
    result = platform_kill_switch(_proposal(), halted, RiskLimits())
    assert not result.passed and "broker outage" in result.message
    assert platform_kill_switch(_proposal(), PortfolioContext(), RiskLimits()).passed
    assert not approved(evaluate_all(_proposal(), halted))  # the whole warden agrees


class _Hash:
    def __init__(self) -> None:
        self.data: dict[str, dict[str, str]] = {}

    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        self.data[key] = dict(mapping)

    async def hgetall(self, key: str) -> dict[str, str]:
        return dict(self.data.get(key, {}))


def test_the_platform_switch_needs_a_reason_and_fails_closed() -> None:
    import asyncio

    from stocksense_trading.platform_switch import read_platform_switch, set_platform_switch

    store = _Hash()
    assert asyncio.run(read_platform_switch(store)).active is False  # type: ignore[arg-type]
    try:
        asyncio.run(set_platform_switch(store, active=True, reason="  ", by="ops", at=AT))  # type: ignore[arg-type]
    except ValueError:
        pass
    else:
        raise AssertionError("a halt without a reason must be refused")
    state = asyncio.run(
        set_platform_switch(store, active=True, reason="broker outage", by="ops", at=AT)  # type: ignore[arg-type]
    )
    assert state.active and asyncio.run(read_platform_switch(store)).reason == "broker outage"  # type: ignore[arg-type]
    asyncio.run(set_platform_switch(store, active=False, reason="", by="ops", at=AT))  # type: ignore[arg-type]
    assert asyncio.run(read_platform_switch(store)).active is False  # type: ignore[arg-type]

    class Broken:
        async def hgetall(self, key: str) -> dict[str, str]:
            raise ConnectionError("redis down")

    unreadable = asyncio.run(read_platform_switch(Broken()))  # type: ignore[arg-type]
    assert unreadable.active  # an unknown switch must not let an order through


def test_a_tenant_may_tighten_its_limits_but_never_loosen_them() -> None:
    import pytest
    from stocksense_trading.risk import limits_from_policy

    tight = limits_from_policy({"max_position_value": 50_000, "max_orders_per_minute": 2})
    assert tight.max_position_value == 50_000 and tight.max_gross_exposure == 1_000_000.0
    for bad in (
        {"max_position_value": 300_000},  # above the platform maximum
        {"max_daily_loss": 0},  # not positive
        {"nonsense": 1},  # unknown
        {"max_sector_pct": True},  # a bool is not a number
        {"circuit_proximity_pct": 0.01},  # a minimum distance may only be raised
    ):
        with pytest.raises(ValueError):
            limits_from_policy(bad)  # type: ignore[arg-type]
    assert limits_from_policy({"circuit_proximity_pct": 0.05}).circuit_proximity_pct == 0.05


def test_every_order_transition_is_counted_by_the_state_it_enters() -> None:
    from stocksense_trading.oms import orders_total

    def count(state: str) -> float:
        return orders_total.labels(state=state)._value.get()  # type: ignore[attr-defined]

    book = OrderBook()
    order = book.create(
        proposal_id="p-metric", symbol="INFY", side="buy", quantity=1, limit_price=None
    )
    before = count("risk_checked")
    book.apply(order.client_order_id, Event.RISK_PASSED)
    assert count("risk_checked") == before + 1


def _approved_order(book: OrderBook, proposal: str = "p-late") -> str:
    order = book.create(
        proposal_id=proposal, symbol="INFY", side="buy", quantity=10, limit_price=100.0
    )
    order.state = State.APPROVED  # the proposal was approved while the market was open
    return order.client_order_id


def test_an_approved_order_submitted_after_the_close_is_rejected_by_the_broker_with_no_fill() -> (
    None
):
    from stocksense_trading.killswitch import KillSwitch

    book = OrderBook()
    cid = _approved_order(book)
    after_close = Market(**{**MARKET.__dict__, "session_time": time(16, 0)})
    result = book.submit(
        cid, kill_switch=KillSwitch(active=False, reason=""), broker=SimBroker(), market=after_close
    )
    assert result.state is State.BROKER_REJECTED
    assert result.filled_quantity == 0 and result.average_price is None  # nothing happened


def test_a_price_that_moved_past_the_band_while_waiting_is_rejected_at_submit() -> None:
    from stocksense_trading.killswitch import KillSwitch

    book = OrderBook()
    cid = _approved_order(book, "p-band")
    moved = Market(
        **{**MARKET.__dict__, "band_low": 60.0, "band_high": 80.0}
    )  # limit 100 is outside
    result = book.submit(
        cid, kill_switch=KillSwitch(active=False, reason=""), broker=SimBroker(), market=moved
    )
    assert result.state is State.BROKER_REJECTED


def test_the_kill_switch_turned_on_during_the_wait_cancels_instead_of_sending() -> None:
    from stocksense_trading.killswitch import KillSwitch

    book = OrderBook()
    cid = _approved_order(book, "p-kill")
    result = book.submit(
        cid, kill_switch=KillSwitch(active=True, reason="x"), broker=SimBroker(), market=MARKET
    )
    assert result.state is State.CANCELLED and result.filled_quantity == 0


def test_submitting_the_same_order_twice_never_sends_it_twice() -> None:
    from stocksense_trading.killswitch import KillSwitch

    book = OrderBook()
    cid = _approved_order(book, "p-dup")
    off = KillSwitch(active=False, reason="")
    first = book.submit(cid, kill_switch=off, broker=SimBroker(), market=MARKET)
    assert first.state in {State.FILLED, State.PARTIALLY_FILLED, State.SUBMITTED}
    with pytest.raises(InvalidTransition):  # a second click: it is no longer approved
        book.submit(cid, kill_switch=off, broker=SimBroker(), market=MARKET)
    assert len(book.orders()) == 1
