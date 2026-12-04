"""The LLM gateway: budget, cache, redaction and call recording around one provider.

The budget is checked before a call, using an estimate that assumes the full `max_tokens` is
produced, so a call that could breach the day's limit never leaves the process. Spend is kept per
UTC day from the injected clock.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import httpx
from stocksense_clock import Clock
from stocksense_observability.metrics import counter, histogram

from stocksense_llm_client.redact import redact

CHARS_PER_TOKEN = 4  # rough English estimate; the budget check is conservative because of it


# Metrics (TRD §17). `task` is the request's `purpose` (classify, extract, critique, narrate, chat).
llm_calls_total = counter(
    "llm_calls", "LLM requests by task and outcome", ["task", "outcome"]
)  # outcome: model, cache, budget_blocked, error
llm_tokens_total = counter("llm_tokens", "LLM tokens by task and direction", ["task", "direction"])
llm_cost_total = counter("llm_cost", "LLM spend in USD by task", ["task"])
llm_latency_seconds = histogram(
    "llm_latency_seconds",
    "Provider round-trip time per model call (cache hits excluded)",
    ["task"],
    buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 60),
)


class BudgetExceeded(RuntimeError):
    """Raised before a call that would take the day's spend over its budget."""


@dataclass(frozen=True)
class LLMRequest:
    system: str
    user: str
    model: str
    purpose: str = "chat"
    max_tokens: int = 512
    temperature: float = 0.0

    def cache_key(self) -> str:
        payload = json.dumps(
            [self.model, self.system, self.user, self.max_tokens, self.temperature],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    cached: bool = False


class LLMProvider(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


class OpenAICompatibleProvider:
    """Any server that speaks the OpenAI chat-completions protocol: a local Ollama or llama.cpp
    server, or a hosted free tier that exposes the same endpoint. The base URL, key and model come
    from configuration, so the provider can be swapped without code changes."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 60.0,
        price_per_million_tokens: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=timeout_seconds,
            transport=transport,
        )
        self._price = price_per_million_tokens

    async def complete(self, request: LLMRequest) -> LLMResponse:
        body = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        response = await self._client.post("/chat/completions", json=body)
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        usage = payload.get("usage", {})
        input_tokens = int(usage.get("prompt_tokens", 0))
        output_tokens = int(usage.get("completion_tokens", 0))
        cost = (input_tokens * self._price[0] + output_tokens * self._price[1]) / 1_000_000
        return LLMResponse(
            text=str(payload["choices"][0]["message"]["content"]),
            model=request.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost,
        )

    async def aclose(self) -> None:
        await self._client.aclose()


@dataclass
class BudgetGuard:
    daily_limit_usd: float
    _spent: dict[date, float] = field(default_factory=dict)

    def spent_on(self, day: date) -> float:
        return self._spent.get(day, 0.0)

    def check(self, day: date, estimated_cost_usd: float) -> None:
        if self.spent_on(day) + estimated_cost_usd > self.daily_limit_usd:
            raise BudgetExceeded(
                f"{day.isoformat()}: spent {self.spent_on(day):.4f} + estimate "
                f"{estimated_cost_usd:.4f} would exceed the daily limit {self.daily_limit_usd:.4f}"
            )

    def record(self, day: date, cost_usd: float) -> None:
        self._spent[day] = self.spent_on(day) + cost_usd


class CallRecorder:
    """Appends every call to a JSON-lines file. A replay reads these back by cache key, so a
    replayed day reuses the recorded responses and reproduces the same beliefs."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def append(self, key: str, request: LLMRequest, response: LLMResponse, day: date) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "key": key,
            "day": day.isoformat(),
            "purpose": request.purpose,
            "model": response.model,
            "text": response.text,
            "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens,
            "cost_usd": response.cost_usd,
        }
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")

    def load(self) -> Mapping[str, LLMResponse]:
        if not self._path.exists():
            return {}
        out: dict[str, LLMResponse] = {}
        for line in self._path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            out[row["key"]] = LLMResponse(
                text=row["text"],
                model=row["model"],
                input_tokens=row["input_tokens"],
                output_tokens=row["output_tokens"],
                cost_usd=row["cost_usd"],
                cached=True,
            )
        return out


# A replaying gateway never calls a model, so it needs no real address.
NO_ENDPOINT = "http://replay.invalid"


def recorder_for(path: str | None) -> CallRecorder | None:
    return CallRecorder(Path(path)) if path else None


class LLMGateway:
    def __init__(
        self,
        provider: LLMProvider,
        *,
        clock: Clock,
        daily_budget_usd: float,
        price_per_million_tokens: tuple[float, float] = (0.0, 0.0),
        recorder: CallRecorder | None = None,
        replay: bool = False,
    ) -> None:
        self._provider = provider
        self._clock = clock
        self._budget = BudgetGuard(daily_budget_usd)
        self._price = price_per_million_tokens
        self._recorder = recorder
        self._replay = replay
        self._cache: dict[str, LLMResponse] = dict(recorder.load()) if recorder else {}

    @property
    def budget(self) -> BudgetGuard:
        return self._budget

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Run one call. Replay mode serves only recorded responses and never calls the model."""
        redacted = LLMRequest(
            system=request.system,
            user=redact(request.user),
            model=request.model,
            purpose=request.purpose,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )
        key = redacted.cache_key()
        task = request.purpose
        if key in self._cache:
            llm_calls_total.labels(task, "cache").inc()
            return replace(self._cache[key], cached=True)
        if self._replay:
            raise LookupError(f"replay mode has no recorded response for {request.purpose!r}")

        day = self._clock.now().date()
        estimate = self._estimate_cost(redacted)
        try:
            self._budget.check(day, estimate)
        except BudgetExceeded:
            llm_calls_total.labels(task, "budget_blocked").inc()
            raise
        started = self._clock.now()
        try:
            response = await self._provider.complete(redacted)
        except Exception:
            llm_calls_total.labels(task, "error").inc()
            raise
        llm_latency_seconds.labels(task).observe((self._clock.now() - started).total_seconds())
        llm_calls_total.labels(task, "model").inc()
        llm_tokens_total.labels(task, "input").inc(response.input_tokens)
        llm_tokens_total.labels(task, "output").inc(response.output_tokens)
        llm_cost_total.labels(task).inc(response.cost_usd)
        self._budget.record(day, response.cost_usd)
        self._cache[key] = response
        if self._recorder is not None:
            self._recorder.append(key, redacted, response, day)
        return response

    def _estimate_cost(self, request: LLMRequest) -> float:
        """Worst case: the whole prompt, plus the full output budget, at the configured price.
        Free tiers and local models are priced at zero, so they never hit the limit."""
        input_tokens = (len(request.system) + len(request.user)) // CHARS_PER_TOKEN
        price_in, price_out = self._price
        return (input_tokens * price_in + request.max_tokens * price_out) / 1_000_000
