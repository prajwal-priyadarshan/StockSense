"""Structured JSON logging (PHASE-01 §6.3.1).

Every log line carries `service`, `env`, and, when set for the current unit of work,
`correlation_id`, `symbol`, `snapshot_id` and `trace_id` — via `contextvars` rather than
threading them through every function call.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_symbol: ContextVar[str | None] = ContextVar("symbol", default=None)
_snapshot_id: ContextVar[str | None] = ContextVar("snapshot_id", default=None)
_trace_id: ContextVar[str | None] = ContextVar("trace_id", default=None)

_STANDARD_LOG_RECORD_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__)


class _JsonFormatter(logging.Formatter):
    def __init__(self, service: str, env: str) -> None:
        super().__init__()
        self._service = service
        self._env = env

    def format(self, record: logging.LogRecord) -> str:
        doc: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "service": self._service,
            "env": self._env,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, var in (
            ("correlation_id", _correlation_id),
            ("symbol", _symbol),
            ("snapshot_id", _snapshot_id),
            ("trace_id", _trace_id),
        ):
            value = var.get()
            if value is not None:
                doc[key] = value

        for key, value in record.__dict__.items():
            if key not in _STANDARD_LOG_RECORD_ATTRS:
                doc[key] = value

        if record.exc_info:
            doc["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(doc, default=str)


def configure_logging(service: str, env: str, level: int = logging.INFO) -> None:
    """Install a JSON handler on the root logger. Call once at service startup."""
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(_JsonFormatter(service=service, env=env))
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


@contextmanager
def bind_context(
    *,
    correlation_id: str | None = None,
    symbol: str | None = None,
    snapshot_id: str | None = None,
    trace_id: str | None = None,
) -> Generator[None, None, None]:
    """Bind fields onto every log line emitted within this context (and its child tasks)."""
    tokens: list[tuple[ContextVar[str | None], Token[str | None]]] = []
    for var, value in (
        (_correlation_id, correlation_id),
        (_symbol, symbol),
        (_snapshot_id, snapshot_id),
        (_trace_id, trace_id),
    ):
        if value is not None:
            tokens.append((var, var.set(value)))
    try:
        yield
    finally:
        for var, token in tokens:
            var.reset(token)
