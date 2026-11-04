"""Runtime-tunable configuration, versioned bitemporally (PHASE-01 §6.2.3, TRD §4).

Every change is recorded with the `known_time` it took effect, so a query "as of" any past
instant reproduces the config that was active then — required for replay determinism (P3).
`RuntimeConfigStore` is a narrow interface so this package does not depend on
`packages/data_access`; a Postgres-backed store (`ledger.config_versions`) is provided there
instead. Callers that also want a `config.changed` event published on every change pass an
`on_change` hook rather than this package depending on `packages/events` directly, which would
create a dependency cycle (`events` needs `config` for connection settings).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pydantic import JsonValue
from stocksense_clock import Clock


@dataclass(frozen=True)
class ConfigVersion:
    key: str
    value: JsonValue
    actor: str
    known_time: datetime


class RuntimeConfigStore(Protocol):
    """Persists and queries versioned runtime config (`ledger.config_versions`)."""

    async def record(self, version: ConfigVersion) -> None: ...

    async def active_as_of(self, key: str, as_of: datetime) -> ConfigVersion | None:
        """The most recent version of `key` with `known_time <= as_of`, or None if never set."""
        ...


class InMemoryRuntimeConfigStore:
    """A `RuntimeConfigStore` backed by a plain dict — for tests, and for services that don't yet
    need the Postgres-backed store."""

    def __init__(self) -> None:
        self._versions: dict[str, list[ConfigVersion]] = {}

    async def record(self, version: ConfigVersion) -> None:
        self._versions.setdefault(version.key, []).append(version)
        self._versions[version.key].sort(key=lambda v: v.known_time)

    async def active_as_of(self, key: str, as_of: datetime) -> ConfigVersion | None:
        candidates = [v for v in self._versions.get(key, []) if v.known_time <= as_of]
        return candidates[-1] if candidates else None


class RuntimeConfig:
    """Reads/writes runtime-tunable parameters "as of" the injected `Clock`'s current time."""

    def __init__(
        self,
        store: RuntimeConfigStore,
        clock: Clock,
        on_change: Callable[[ConfigVersion], Awaitable[None]] | None = None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._on_change = on_change

    async def get(self, key: str, default: JsonValue = None) -> JsonValue:
        version = await self._store.active_as_of(key, self._clock.now())
        return version.value if version is not None else default

    async def set(self, key: str, value: JsonValue, actor: str) -> None:
        version = ConfigVersion(key=key, value=value, actor=actor, known_time=self._clock.now())
        await self._store.record(version)
        if self._on_change is not None:
            await self._on_change(version)
