# Redis keys: what the code actually uses

Checked against the code on 2026-11-24 (REMAINING-WORK M-05). This compares the table in
`docs/TRD.md` §8.5 with the keys the code builds. The TRD table is the plan; this file says what is
true today. Tenant-scoped keys are built in one place, `stocksense_tenancy.keys.tenant_key`, which
forms `t:{tenant_id}:{kind}[:part...]` and refuses a part containing `:`, `*` or a space, so a key
cannot be forged to reach another tenant's namespace.

| TRD key | Class | In the code | Notes |
|---|---|---|---|
| `live:{symbol}` | S | Yes | `data_access/live_state.py` (hash, and pub/sub) |
| `belief:{symbol}:{h}` | S | Yes | `data_access/belief_hot_copy.py`, written by the belief engine and the end-of-day job |
| `screener:{list}` | S | **Differs** | The gateway reads `screener:{name}:{horizon}` (a sorted set) and `screener:{name}:{horizon}:reasons` (a hash of per-symbol reasons) |
| `status:feed` | S | Yes | `tick_ingest/feed_status.py`; read by `/v1/system/status` |
| `status:market` | S | **No** | Market session is computed from the clock and holiday calendar, not stored |
| `status:source:{name}` | S | **No** | Not written anywhere |
| `killswitch:platform` | P | **Differs** | The key is `platform:killswitch` (`trading/platform_switch.py`) |
| `t:{tenant}:alerts` | T | **No** | Alert delivery goes over the `alert.triggered` Kafka topic and the push service, not a Redis channel |
| `t:{tenant}:orders` | T | **No** | The `orders` channel is not built (REMAINING-WORK H-gaps) |
| `t:{tenant}:killswitch` | T | **No** | A tenant's kill switch is stored in Postgres (`trading` schema), not Redis |
| `t:{tenant}:quota:{dim}:{window}` | T | Yes | `quotas/core.py`, built with `tenant_key`; expires after twice the window |
| `t:{tenant}:ws` | T | **No** | The push service does not keep a connection set in Redis yet |
| `idem:{consumer}:{event_id}` | none | Yes | `data_access/redis.py` (string with TTL) |
| `lock:{name}` | none | Yes | `data_access/redis.py` (string with TTL) |

Keys the code uses that the TRD table does not list:

| Key | Class | Where | Purpose |
|---|---|---|---|
| `t:{tenant}:usage:{dim}:{yyyymmdd}` | T | `quotas/core.py` | The day's total per dimension, kept longer than the short rate-limit window |
| `platform:quota:heartbeat` | P | `quotas/core.py` | A long-lived key a monitor checks, to notice quotas have stopped being enforced |

Every tenant-scoped key above goes through `tenant_key`, so the "class T keys are tenant-prefixed"
requirement holds for all the ones that exist. Of the 14 keys in the TRD table, 6 exist as documented,
2 exist under a different name or shape, and 6 do not exist. Of its five class T keys, only the quota
key exists (the usage key beside it is an addition); the other four were designed for a Redis-based
delivery path that the code replaced with Kafka and Postgres, so the TRD table should be corrected to
match when the next TRD pass is made.
