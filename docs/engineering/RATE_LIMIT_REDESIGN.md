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
| 8 workers × 200, limit 200, reserve=8 | allowed==200, denied==1400, db_count==200 |
| 8×200 reserve=1 (pre-refund-align) | allowed==200, db_count==1600 (denied inflated) |

Sources: `benchmarks/results/ratelimit_reserve_*_2026-12-13.json`.

## 2026-12-13 — Align reserve=1 deny refunds

`reserve=1` previously left every denied upsert in `api_rate_counters`, so
a 429 storm drove `db_count` to allowed+denied. `reserve>1` already
refunded overclaim. Denied units are now refunded for `reserve=1` too:
`db_count` stays at the limit after saturation. Write amplification on
429 storms remains (upsert+refund); Redis is still deferred.

## Production recommendation (not yet defaulted)

Keep default `reserve=1` until an ops review sets K for tile traffic. Suggested
trial: `MERIDIAN_RATELIMIT_RESERVE=8` on multi-worker gateway with monitoring of
`api_rate_counters` and 429 rates. Do not introduce Redis until reserve-batch
headroom is insufficient.

Ops checklist / dry-check: `python scripts/ratelimit_reserve_trial.py`.
Optional scratch-DB bench: add `--run-bench` (requires `MERIDIAN_PG_DB` containing
`test`).

## Local reservation visibility (2026-12-13)

`ratelimit.reservation_snapshot()` exposes process-local bucket sizes
(`reserve_size`, `units_held`, per-slot remaining). Included under
`usage_summary()["local_reservations"]` for ops trials; does not read Postgres.

## Stale bucket hygiene (2026-12-13)

When `MERIDIAN_RATELIMIT_RESERVE>1`, `check_and_increment` drops process-local
buckets whose `window_epoch` is not the current window before claiming. Prevents
unbounded `_RESERVE` growth across successive minutes on long-lived workers.

## Options (history)

| Option | Verdict |
| --- | --- |
| A. Postgres upsert / req | Baseline (reserve=1) |
| B. Reserve batches | **Implemented**, flag default 1 |
| C. Redis INCR | Deferred |
| D. Go sidecar | Deferred |
| E. In-process cache | **Rejected** |
