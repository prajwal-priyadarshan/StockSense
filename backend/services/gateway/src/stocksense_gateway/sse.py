"""Server-Sent Events wire format, shared by every SSE endpoint (chat, deep-analysis progress)."""

from __future__ import annotations

import json
from typing import Any


def sse_event(event: str, payload: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n".encode()
