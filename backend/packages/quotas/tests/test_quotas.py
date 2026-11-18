import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from stocksense_quotas import Dimension, QuotaExceeded, QuotaService, enforces_quota, limit_for
from stocksense_tenancy import Role, TenantContext

T0 = datetime(2026, 11, 17, 5, 0, 30, tzinfo=UTC)


class MemoryCounter:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}

    async def incr(self, key: str, ttl_seconds: int) -> int:
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]


def ctx(plan: str = "free", **quotas: int) -> TenantContext:
    return TenantContext(uuid.uuid4(), uuid.uuid4(), Role.OWNER, plan=plan, quotas=quotas)


def test_counts_up_to_the_limit_then_refuses_with_a_reset_time() -> None:
    asyncio.run(_test_counts_up_to_the_limit_then_refuses_with_a_reset_time())


async def _test_counts_up_to_the_limit_then_refuses_with_a_reset_time() -> None:
    clock = {"now": T0}
    service = QuotaService(MemoryCounter(), lambda: clock["now"])
    c = ctx(chat_turns=3)
    for expected in (1, 2, 3):
        assert await service.consume(c, Dimension.CHAT_TURNS) == expected
    with pytest.raises(QuotaExceeded) as err:
        await service.consume(c, Dimension.CHAT_TURNS)
    assert (err.value.limit, err.value.observed) == (3, 4)
    assert err.value.reset_at == datetime(2026, 11, 18, 0, 0, tzinfo=UTC)


def test_a_new_window_starts_from_zero() -> None:
    asyncio.run(_test_a_new_window_starts_from_zero())


async def _test_a_new_window_starts_from_zero() -> None:
    clock = {"now": T0}
    service = QuotaService(MemoryCounter(), lambda: clock["now"])
    c = ctx(api_requests=1)
    await service.consume(c, Dimension.API_REQUESTS)
    with pytest.raises(QuotaExceeded):
        await service.consume(c, Dimension.API_REQUESTS)
    clock["now"] = T0 + timedelta(seconds=60)
    assert await service.consume(c, Dimension.API_REQUESTS) == 1


def test_tenants_have_separate_counters() -> None:
    asyncio.run(_test_tenants_have_separate_counters())


async def _test_tenants_have_separate_counters() -> None:
    service = QuotaService(MemoryCounter(), lambda: T0)
    a, b = ctx(api_requests=1), ctx(api_requests=1)
    await service.consume(a, Dimension.API_REQUESTS)
    assert await service.consume(b, Dimension.API_REQUESTS) == 1  # a's use does not touch b


def test_override_replaces_the_limit_but_keeps_the_plan_window() -> None:
    assert limit_for(ctx(), Dimension.CHAT_TURNS).limit == 50
    got = limit_for(ctx(chat_turns=7), Dimension.CHAT_TURNS)
    assert (got.limit, got.window_seconds) == (7, 86_400)
    assert limit_for(ctx("pro"), Dimension.CHAT_TURNS).limit == 500


def test_decorator_refuses_before_running_the_body() -> None:
    asyncio.run(_test_decorator_refuses_before_running_the_body())


async def _test_decorator_refuses_before_running_the_body() -> None:
    service = QuotaService(MemoryCounter(), lambda: T0)
    calls: list[int] = []

    @enforces_quota(Dimension.DEEP_ANALYSES)
    async def run(c: TenantContext, *, quota: QuotaService) -> str:
        calls.append(1)
        return "ok"

    c = ctx(deep_analyses=1)
    assert await run(c, quota=service) == "ok"
    with pytest.raises(QuotaExceeded):
        await run(c, quota=service)
    assert calls == [1]


def test_every_use_also_counts_toward_the_days_total_and_the_key_round_trips() -> None:
    from datetime import date

    from stocksense_quotas import parse_usage_key, usage_key

    counter = MemoryCounter()
    service = QuotaService(counter, lambda: T0)
    c = ctx()

    async def go() -> None:
        for _ in range(3):
            await service.consume(c, Dimension.CHAT_TURNS)

    asyncio.run(go())
    day = date(2026, 11, 17)
    assert counter.values[usage_key(c, Dimension.CHAT_TURNS, day)] == 3
    assert parse_usage_key(usage_key(c, Dimension.CHAT_TURNS, day)) == (
        c.tenant_id, "chat_turns", day,
    )  # fmt: skip
    assert parse_usage_key("t:not-a-uuid:usage:x:20261117") is None
    assert parse_usage_key("t:" + str(c.tenant_id) + ":quota:chat_turns:99") is None


def test_a_failing_usage_counter_never_breaks_the_quota_check() -> None:
    class Flaky(MemoryCounter):
        async def incr(self, key: str, ttl_seconds: int) -> int:
            if ":usage:" in key:
                raise ConnectionError("redis blip")
            return await super().incr(key, ttl_seconds)

    service = QuotaService(Flaky(), lambda: T0)
    assert asyncio.run(service.consume(ctx(), Dimension.CHAT_TURNS)) == 1


def test_a_wiped_counter_store_is_noticed_and_reported_once_per_reset() -> None:
    class Store(MemoryCounter):
        async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
            if key in self.values:
                return False
            self.values[key] = 1
            return True

    store = Store()
    resets: list[str] = []
    clock = {"now": T0}
    service = QuotaService(store, lambda: clock["now"], on_store_reset=resets.append)
    c = ctx()

    async def go() -> None:
        await service.consume(c, Dimension.CHAT_TURNS)
        assert resets == []  # the first sight of the heartbeat is just startup
        clock["now"] += timedelta(seconds=40)
        await service.consume(c, Dimension.CHAT_TURNS)
        assert resets == []  # still there
        store.values.clear()  # Redis restarted without its data
        clock["now"] += timedelta(seconds=40)
        await service.consume(c, Dimension.CHAT_TURNS)
        assert len(resets) == 1 and "reset" in resets[0]
        clock["now"] += timedelta(seconds=40)
        await service.consume(c, Dimension.CHAT_TURNS)
        assert len(resets) == 1  # reported once, not on every request

    asyncio.run(go())
