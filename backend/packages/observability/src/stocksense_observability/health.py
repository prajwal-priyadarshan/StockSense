"""Health/readiness helpers, framework-agnostic so any service's `/healthz` and `/readyz` can use
them (PHASE-01 §6.3.4).

Liveness (`/healthz`) means the process can run Python — call with no checks. Readiness
(`/readyz`) means every declared dependency (DB, Redis, broker, ...) actually responds.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

#: A check raises on failure; its return value is ignored.
HealthCheck = Callable[[], Awaitable[None]]


@dataclass(frozen=True)
class HealthStatus:
    healthy: bool
    checks: dict[str, str] = field(default_factory=dict)


async def run_checks(checks: dict[str, HealthCheck]) -> HealthStatus:
    results: dict[str, str] = {}
    healthy = True
    for name, check in checks.items():
        try:
            await check()
        except Exception as exc:  # noqa: BLE001 - any dependency failure means "not ready"
            results[name] = f"error: {exc}"
            healthy = False
        else:
            results[name] = "ok"
    return HealthStatus(healthy=healthy, checks=results)
