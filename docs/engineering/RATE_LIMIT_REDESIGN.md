# Gateway rate-limit redesign notes

**Status:** PROPOSED design research. Not implemented.  
**Constraint:** ADR-0015 — workers must share one counter. In-process caches that under-count are rejected (`DECISION_LOG.md`).

## CURRENT behaviour

`meridian.gateway.ratelimit.check_and_increment` performs one
`INSERT … ON CONFLICT DO UPDATE … RETURNING count` per authenticated
request against `api_rate_counters`. Correct under concurrency; write-heavy.

## Goals

1. Preserve global shared count across gateway workers.
2. Reduce per-request Postgres write amplification under tile traffic.
3. Keep failure mode fail-closed (unavailable limiter → deny or degrade explicitly).
4. Remain runnable locally without Redis/NATS required.

## Options

| Option | Shared? | Write load | Complexity | Verdict |
| --- | --- | --- | --- | --- |
| A. Keep Postgres upsert | Yes | 1 write/req | Low | CURRENT baseline |
| B. Postgres upsert + reserved batches (claim N, consume locally) | Yes if claim atomic | 1 write / N req | Medium | Promising; must not exceed limit by >N-1 |
| C. Redis INCR + TTL window | Yes (Redis) | Redis only | Medium | Good at scale; needs local fallback story |
| D. Go sidecar token bucket synced to Postgres | Yes if sync correct | Low to PG | High | Deferred until Go workers exist |
| E. In-process cache of count | **No** | Low | Low | **Rejected** |

## Recommended next experiment

Implement **Option B** behind a flag `MERIDIAN_RATELIMIT_RESERVE=1` (default off):

1. `UPDATE … SET count = count + K WHERE count + K <= limit RETURNING …` or insert claim row.
2. Worker holds local remaining allowance for that window.
3. On worker crash, at most K-1 unused reserved requests are “lost” to the limit (conservative), never an under-count that allows overload beyond `limit + K`.

Acceptance: multi-process load test shows no process exceeds `limit_rpm + K` aggregate, and p99 gateway latency drops vs baseline A on identical hardware.

## Non-goals

- Changing API key auth caching (already separate, TTL-based).
- Dropping usage event inserts without a separate metering design.
