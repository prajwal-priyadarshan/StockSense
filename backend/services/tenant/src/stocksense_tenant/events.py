"""Events the tenant service emits (REMAINING-WORK A-41). The bus wiring (topics and schemas, L-01)
is separate; the service depends only on this small protocol, so it is testable without Kafka."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol


class EventSink(Protocol):
    async def publish(
        self, event_type: str, tenant_id: uuid.UUID | None, payload: dict[str, Any]
    ) -> None: ...


class NullEvents:
    async def publish(
        self, event_type: str, tenant_id: uuid.UUID | None, payload: dict[str, Any]
    ) -> None:
        return None


@dataclass
class RecordedEvents:
    """For tests: keeps what was published."""

    events: list[tuple[str, uuid.UUID | None, dict[str, Any]]] = field(default_factory=list)

    async def publish(
        self, event_type: str, tenant_id: uuid.UUID | None, payload: dict[str, Any]
    ) -> None:
        self.events.append((event_type, tenant_id, payload))
