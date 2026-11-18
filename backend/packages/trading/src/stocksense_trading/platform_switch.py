"""The platform kill switch (REMAINING-WORK H-05, PRD AC6.7).

One switch for every workspace, operated by the platform and not by a tenant. While it is on, no
tenant's proposal passes the Risk Warden and no order is submitted; tenants cannot turn it off.
It lives in Redis (platform state, class P) so every process sees a change at once, and it is read
on every check. If Redis cannot be read the answer is "halted": an unknown switch must not let an
order through.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

KEY = "platform:killswitch"


class HashStore(Protocol):
    async def hset(self, key: str, mapping: dict[str, str]) -> None: ...
    async def hgetall(self, key: str) -> dict[str, str]: ...


@dataclass(frozen=True)
class PlatformSwitch:
    active: bool
    reason: str = ""
    by: str = ""
    at: str = ""


async def read_platform_switch(store: HashStore) -> PlatformSwitch:
    """The current state. Unreadable means halted (fail closed)."""
    try:
        fields = await store.hgetall(KEY)
    except Exception as exc:  # noqa: BLE001 - fail closed on any read failure
        return PlatformSwitch(True, f"platform switch unreadable: {type(exc).__name__}")
    return PlatformSwitch(
        active=fields.get("active") == "1",
        reason=fields.get("reason", ""),
        by=fields.get("by", ""),
        at=fields.get("at", ""),
    )


async def set_platform_switch(
    store: HashStore, *, active: bool, reason: str, by: str, at: datetime
) -> PlatformSwitch:
    if active and not reason.strip():
        raise ValueError("a reason is required to halt trading")
    state = PlatformSwitch(active, reason.strip(), by, at.isoformat())
    await store.hset(
        KEY,
        {"active": "1" if active else "0", "reason": state.reason, "by": by, "at": state.at},
    )
    return state
