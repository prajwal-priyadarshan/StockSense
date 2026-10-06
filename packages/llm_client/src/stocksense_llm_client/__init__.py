"""StockSense LLM gateway (PHASE-05, ADR-0006).

Every model call goes through `LLMGateway`, which enforces the daily budget before a call is made,
caches identical prompts, redacts personal data, and records each call so a replay can reuse the
recorded responses instead of calling a model again.
"""

from stocksense_llm_client.gateway import (
    BudgetExceeded,
    CallRecorder,
    LLMGateway,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    OpenAICompatibleProvider,
)
from stocksense_llm_client.redact import redact

__version__ = "0.1.0"

__all__ = [
    "BudgetExceeded",
    "CallRecorder",
    "LLMGateway",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "OpenAICompatibleProvider",
    "__version__",
    "redact",
]
