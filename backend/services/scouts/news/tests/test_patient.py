import asyncio

import httpx
import pytest
from stocksense_llm_client import LLMRequest, LLMResponse
from stocksense_news_scout.collect import PatientProvider

REQUEST = LLMRequest(system="s", user="u", model="m", purpose="extract")


def _limited(retry_after: str = "7") -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://example.com")
    response = httpx.Response(429, headers={"retry-after": retry_after}, request=request)
    return httpx.HTTPStatusError("429", request=request, response=response)


class _Provider:
    def __init__(self, failures: int) -> None:
        self.failures = failures

    async def complete(self, request: LLMRequest) -> LLMResponse:
        if self.failures:
            self.failures -= 1
            raise _limited()
        return LLMResponse("[]", "m", 1, 1, 0.0)


def _run(provider: _Provider) -> tuple[LLMResponse, list[float]]:
    waits: list[float] = []

    async def wait(seconds: float) -> None:
        waits.append(seconds)

    return asyncio.run(PatientProvider(provider, wait=wait).complete(REQUEST)), waits


def test_a_rate_limit_is_waited_out_as_long_as_the_provider_asks() -> None:
    response, waits = _run(_Provider(2))
    assert response.text == "[]" and waits == [7.0, 7.0]


def test_a_limit_that_does_not_lift_is_passed_on() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        _run(_Provider(9))
