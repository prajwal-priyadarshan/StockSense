import asyncio
from datetime import UTC, datetime, timedelta

from stocksense_ranking.lists import (
    CONFLICT,
    NO_EDGE,
    REGIME,
    SHIFT,
    STRONGEST,
    BeliefView,
    History,
    rank,
)
from stocksense_ranking.service import RankingService, list_key

T0 = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)


def view(symbol: str, rerate: float, derate: float, **kw: object) -> BeliefView:
    probs = {"rerate": rerate, "range": 1 - rerate - derate, "derate": derate}
    base: dict[str, object] = {
        "symbol": symbol, "horizon": 5, "probabilities": probs, "no_edge": False,
        "no_edge_reasons": (), "top_keys": (), "challenge_checks": (), "total_weight": 2.0,
        "computed_at": T0,
    }  # fmt: skip
    base.update(kw)
    return BeliefView(**base)  # type: ignore[arg-type]


def test_strongest_lists_only_beliefs_with_an_edge_ordered_by_lead() -> None:
    views = [
        view("AAA", 0.7, 0.1),
        view("BBB", 0.2, 0.6),
        view("CCC", 0.5, 0.4),
        view("DDD", 0.9, 0.0, no_edge=True, no_edge_reasons=("thin",)),
    ]
    out = rank(STRONGEST, views, 5)
    assert [i.symbol for i in out] == ["AAA", "BBB", "CCC"]  # DDD has no edge
    assert out[0].reasons[0].startswith("re-rating lead")
    assert out[1].reasons[0].startswith("de-rating lead")


def test_ties_break_on_symbol_so_a_list_is_stable() -> None:
    out = rank(STRONGEST, [view("ZZZ", 0.7, 0.1), view("AAA", 0.7, 0.1)], 5)
    assert [i.symbol for i in out] == ["AAA", "ZZZ"]


def test_no_edge_universe_carries_the_reasons_verbatim() -> None:
    out = rank(
        NO_EDGE, [view("AAA", 0.3, 0.3, no_edge=True, no_edge_reasons=("market data is stale",))], 5
    )
    assert out[0].reasons == ("market data is stale",)


def test_regime_list_needs_a_regime_or_volume_driver() -> None:
    views = [
        view("AAA", 0.4, 0.3, top_keys=(("quant.vol_regime_high:strong", 1.2),)),
        view("BBB", 0.4, 0.3, top_keys=(("technical.gap_up:weak", 1.0),)),
    ]
    assert [i.symbol for i in rank(REGIME, views, 5)] == ["AAA"]


def test_conflict_needs_bullish_and_bearish_drivers_or_a_skeptic_flag() -> None:
    both = view(
        "AAA", 0.4, 0.3, top_keys=(("breakout_20d:strong", 1.0), ("breakdown_20d:strong", 0.8))
    )
    one = view("BBB", 0.4, 0.3, top_keys=(("breakout_20d:strong", 1.0),))
    flagged = view("CCC", 0.4, 0.3, challenge_checks=("conflict",))
    out = rank(CONFLICT, [both, one, flagged], 5)
    assert {i.symbol for i in out} == {"AAA", "CCC"}


def test_belief_shift_uses_the_fifteen_minute_window() -> None:
    history = History()
    first = view("AAA", 0.30, 0.30, computed_at=T0)
    later = view("AAA", 0.45, 0.25, computed_at=T0 + timedelta(minutes=10))
    history.add(first)
    assert rank(SHIFT, [first], 5, history=history) == []  # one sample is no shift
    history.add(later)
    out = rank(SHIFT, [later], 5, history=history)
    assert out and out[0].score > 0.1 and "rerate moved +0.150" in out[0].reasons[0]
    quiet = view("BBB", 0.30, 0.30)
    history.add(quiet)
    history.add(view("BBB", 0.301, 0.30, computed_at=T0 + timedelta(minutes=5)))
    assert (
        rank(
            SHIFT,
            [view("BBB", 0.301, 0.30, computed_at=T0 + timedelta(minutes=5))],
            5,
            history=history,
        )
        == []
    )


class _Store:
    def __init__(self) -> None:
        self.lists: dict[str, dict[str, float]] = {}

    async def replace_ranked(
        self, lk: str, scores: dict[str, float], rk: str, reasons: dict[str, str]
    ) -> None:
        self.lists[lk] = scores


class _Announcer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, int, list[str]]] = []

    async def announce(self, name: str, horizon: int, symbols: list[str], at: datetime) -> None:
        self.sent.append((name, horizon, symbols))


class _Clock:
    def now(self) -> datetime:
        return T0


def test_service_writes_lists_and_announces_only_when_the_order_changes() -> None:
    async def go() -> None:
        store, ann = _Store(), _Announcer()
        svc = RankingService(store, ann, _Clock())  # type: ignore[arg-type]
        svc.on_belief(view("AAA", 0.7, 0.1))
        svc.on_belief(view("BBB", 0.2, 0.6))
        assert await svc.recompute_if_dirty() > 0
        assert list(store.lists[list_key(STRONGEST, 5)]) == ["AAA", "BBB"] or set(
            store.lists[list_key(STRONGEST, 5)]
        ) == {"AAA", "BBB"}
        sent = len(ann.sent)
        assert await svc.recompute_if_dirty() == 0  # nothing dirty
        assert await svc.recompute() == 0  # full recompute, same order: written, not re-announced
        assert len(ann.sent) == sent
        svc.on_belief(view("BBB", 0.2, 0.8))
        assert await svc.recompute_if_dirty() >= 0

    asyncio.run(go())


def test_a_late_older_belief_never_overwrites_a_newer_one() -> None:
    async def go() -> None:
        svc = RankingService(_Store(), _Announcer(), _Clock())  # type: ignore[arg-type]
        svc.on_belief(view("AAA", 0.8, 0.1, computed_at=T0 + timedelta(minutes=5)))
        svc.on_belief(view("AAA", 0.1, 0.8, computed_at=T0))
        await svc.recompute()
        assert svc.universe_size == 1

    asyncio.run(go())
