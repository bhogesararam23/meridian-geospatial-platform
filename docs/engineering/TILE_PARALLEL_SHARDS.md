# Parallel tile encode shards — research note

**Status:** research planning helpers (`meridian.tile.shard_plan`).  
Production spool encode remains sequential unless explicitly opted in.

## Intent

Partition ``(z,x,y)`` keys into stable shards so co-located workers can
claim disjoint work. Pair with `TileSpool.recovery_report` after an
interrupted build to measure remaining work.

## Non-goals

- Kubernetes / Kafka fan-out.
- Changing default BUILD 1.3 encode concurrency without evidence.
- Claiming wall-time speedups without a measured dual-run.

## Next

1. Opt-in multi-process encode bench on a scratch spool (not pilot activate).
2. Compare RSS and wall vs sequential on the same tile set.
