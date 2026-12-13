# Gateway rate-limit redesign notes

**Status:** Option B landed behind `MERIDIAN_RATELIMIT_RESERVE` (default **1** =
legacy per-request upsert). Production default remains conservative.

**Constraint:** ADR-0015 — workers must share one counter. In-process caches that
under-count are rejected (`DECISION_LOG.md`).

## CURRENT behaviour

`meridian.gateway.ratelimit.check_and_increment` upserts against
`api_rate_counters`. With `MERIDIAN_RATELIMIT_RESERVE=K` (K>1), each upsert
claims up to K units and the worker consumes a local allowance before the next
claim. Shared correctness preserved; crash may “lose” up to K−1 reserved units
to the limit (fail-closed bias).

## Evidence (2026-12-13)

| Setup | Result |
| --- | --- |
| Single-process reserve=1 → 8 | ~324 → ~2896 rps (n=2000) |
| 4 workers × 80, limit 100, reserve=8 | allowed==100, denied==220, db_count==100 |

Sources: `benchmarks/results/ratelimit_reserve_*_2026-12-13.json`.

## Production recommendation (not yet defaulted)

Keep default `reserve=1` until an ops review sets K for tile traffic. Suggested
trial: `MERIDIAN_RATELIMIT_RESERVE=8` on multi-worker gateway with monitoring of
`api_rate_counters` and 429 rates. Do not introduce Redis until reserve-batch
headroom is insufficient.

## Options (history)

| Option | Verdict |
| --- | --- |
| A. Postgres upsert / req | Baseline (reserve=1) |
| B. Reserve batches | **Implemented**, flag default 1 |
| C. Redis INCR | Deferred |
| D. Go sidecar | Deferred |
| E. In-process cache | **Rejected** |
