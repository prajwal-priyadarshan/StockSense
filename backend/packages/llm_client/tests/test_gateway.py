import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from stocksense_clock import ReplayClock
from stocksense_llm_client import (
    BudgetExceeded,
    CallRecorder,
    LLMGateway,
    LLMRequest,
    LLMResponse,
    OpenAICompatibleProvider,
    redact,
)

NOW = datetime(2026, 10, 6, 10, 0, tzinfo=UTC)


@dataclass
class _FakeProvider:
    cost: float = 0.0
    calls: int = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        return LLMResponse(
            text=f"answer {self.calls}",
            model=request.model,
            input_tokens=10,
            output_tokens=5,
            cost_usd=self.cost,
        )


def _request(user: str = "hello") -> LLMRequest:
    return LLMRequest(system="be brief", user=user, model="m", purpose="test", max_tokens=50)


def _gateway(provider: _FakeProvider, *, budget: float = 1.0, **kwargs: object) -> LLMGateway:
    return LLMGateway(
        provider,
        clock=ReplayClock(NOW),
        daily_budget_usd=budget,
        **kwargs,  # type: ignore[arg-type]
    )


def test_identical_prompts_are_served_from_cache_after_one_call() -> None:
    asyncio.run(_test_identical_prompts_are_served_from_cache_after_one_call())


async def _test_identical_prompts_are_served_from_cache_after_one_call() -> None:
    provider = _FakeProvider()
    gateway = _gateway(provider)
    first = await gateway.complete(_request())
    second = await gateway.complete(_request())
    assert provider.calls == 1
    assert second.text == first.text
    assert second.cached and not first.cached


def test_budget_stops_a_call_before_it_is_made() -> None:
    asyncio.run(_test_budget_stops_a_call_before_it_is_made())


async def _test_budget_stops_a_call_before_it_is_made() -> None:
    provider = _FakeProvider(cost=0.0)
    gateway = _gateway(provider, budget=0.001, price_per_million_tokens=(10.0, 10.0))
    with pytest.raises(BudgetExceeded):
        await gateway.complete(_request("x" * 4000))
    assert provider.calls == 0  # the hard stop fired before any model call


def test_spend_accumulates_per_day_and_resets_the_next_day() -> None:
    asyncio.run(_test_spend_accumulates_per_day_and_resets_the_next_day())


async def _test_spend_accumulates_per_day_and_resets_the_next_day() -> None:
    # The gateway prices calls at the provider's rate, so each call's estimate is 0.6: 50 output
    # tokens at 12,000 per million.
    provider = _FakeProvider(cost=0.6)
    gateway = _gateway(provider, budget=1.0, price_per_million_tokens=(0.0, 12_000.0))
    await gateway.complete(_request("a"))
    with pytest.raises(BudgetExceeded):
        await gateway.complete(_request("b"))  # 0.6 spent, another 0.6 would exceed 1.0
    assert gateway.budget.spent_on(NOW.date()) == pytest.approx(0.6)


def test_free_models_are_never_blocked_by_the_budget() -> None:
    asyncio.run(_test_free_models_are_never_blocked_by_the_budget())


async def _test_free_models_are_never_blocked_by_the_budget() -> None:
    provider = _FakeProvider(cost=0.0)
    gateway = _gateway(provider, budget=0.0)  # zero budget, zero price: still allowed
    await gateway.complete(_request())
    assert provider.calls == 1


def test_prompts_are_redacted_before_they_are_sent_or_cached() -> None:
    asyncio.run(_test_prompts_are_redacted_before_they_are_sent_or_cached())


async def _test_prompts_are_redacted_before_they_are_sent_or_cached() -> None:
    seen: list[str] = []

    class _Spy(_FakeProvider):
        async def complete(self, request: LLMRequest) -> LLMResponse:
            seen.append(request.user)
            return await super().complete(request)

    gateway = _gateway(_Spy())
    await gateway.complete(_request("mail me at trader@example.com or call 9876543210"))
    assert "trader@example.com" not in seen[0]
    assert "9876543210" not in seen[0]


def test_recorded_calls_replay_without_calling_the_model(tmp_path: Path) -> None:
    asyncio.run(_test_recorded_calls_replay_without_calling_the_model(tmp_path))


async def _test_recorded_calls_replay_without_calling_the_model(tmp_path: Path) -> None:
    recorder = CallRecorder(tmp_path / "llm_calls.jsonl")
    provider = _FakeProvider()
    await _gateway(provider, recorder=recorder).complete(_request("replay me"))

    replay_provider = _FakeProvider()
    replay = _gateway(replay_provider, recorder=recorder, replay=True)
    result = await replay.complete(_request("replay me"))
    assert result.text == "answer 1"
    assert replay_provider.calls == 0

    with pytest.raises(LookupError):
        await replay.complete(_request("never recorded"))


def test_redact_removes_emails_phones_and_pan_numbers() -> None:
    text = "PAN ABCDE1234F, mail a.b@c.io, phone +91 98765 43210"
    cleaned = redact(text)
    assert "[pan]" in cleaned and "[email]" in cleaned and "[phone]" in cleaned
    assert "ABCDE1234F" not in cleaned


def test_openai_compatible_adapter_parses_a_chat_completion() -> None:
    asyncio.run(_test_openai_compatible_adapter_parses_a_chat_completion())


async def _test_openai_compatible_adapter_parses_a_chat_completion() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == "m"
        assert body["messages"][0]["role"] == "system"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "hello there"}}],
                "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 500_000},
            },
        )

    provider = OpenAICompatibleProvider(
        "http://llm.local/v1",
        "key",
        transport=httpx.MockTransport(handler),
        price_per_million_tokens=(1.0, 2.0),
    )
    response = await provider.complete(_request())
    assert response.text == "hello there"
    assert response.cost_usd == pytest.approx(2.0)  # 1M in at $1 + 0.5M out at $2 per million
    await provider.aclose()


def _metric(name: str, **labels: str) -> float:
    from stocksense_observability.metrics import REGISTRY

    value = REGISTRY.get_sample_value(name, labels)
    return 0.0 if value is None else value


def test_gateway_records_calls_tokens_cost_and_latency_per_task() -> None:
    asyncio.run(_test_gateway_records_metrics())


async def _test_gateway_records_metrics() -> None:
    task = "metrics_ok"
    request = LLMRequest(system="s", user="metrics ok", model="m", purpose=task, max_tokens=50)
    before_calls = _metric("stocksense_llm_calls_total", task=task, outcome="model")
    before_cache = _metric("stocksense_llm_calls_total", task=task, outcome="cache")
    before_cost = _metric("stocksense_llm_cost_total", task=task)
    before_in = _metric("stocksense_llm_tokens_total", task=task, direction="input")
    before_lat = _metric("stocksense_llm_latency_seconds_count", task=task)
    gateway = _gateway(_FakeProvider(cost=0.25))
    await gateway.complete(request)
    await gateway.complete(request)  # served from the cache

    assert _metric("stocksense_llm_calls_total", task=task, outcome="model") == before_calls + 1
    assert _metric("stocksense_llm_calls_total", task=task, outcome="cache") == before_cache + 1
    assert _metric("stocksense_llm_cost_total", task=task) == pytest.approx(before_cost + 0.25)
    assert _metric("stocksense_llm_tokens_total", task=task, direction="input") == before_in + 10
    # one provider round trip observed; the cache hit adds nothing
    assert _metric("stocksense_llm_latency_seconds_count", task=task) == before_lat + 1


def test_gateway_counts_budget_blocks_and_provider_errors() -> None:
    asyncio.run(_test_gateway_counts_blocks_and_errors())


async def _test_gateway_counts_blocks_and_errors() -> None:
    task = "metrics_fail"
    blocked_before = _metric("stocksense_llm_calls_total", task=task, outcome="budget_blocked")
    error_before = _metric("stocksense_llm_calls_total", task=task, outcome="error")
    big = LLMRequest(system="s", user="x" * 4000, model="m", purpose=task, max_tokens=50)
    gateway = _gateway(_FakeProvider(), budget=0.001, price_per_million_tokens=(10.0, 10.0))
    with pytest.raises(BudgetExceeded):
        await gateway.complete(big)

    class _Broken:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            raise RuntimeError("provider down")

    broken = LLMGateway(_Broken(), clock=ReplayClock(NOW), daily_budget_usd=1.0)
    with pytest.raises(RuntimeError):
        await broken.complete(
            LLMRequest(system="s", user="boom", model="m", purpose=task, max_tokens=50)
        )

    assert (
        _metric("stocksense_llm_calls_total", task=task, outcome="budget_blocked")
        == blocked_before + 1
    )
    assert _metric("stocksense_llm_calls_total", task=task, outcome="error") == error_before + 1
