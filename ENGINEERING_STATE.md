# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign `71b6976` → ~60 commits).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (y-down convention decided for Rust).
- Do not enable production flags without review:
  `MERIDIAN_ROUTING_FROM_PACKAGE`, `MERIDIAN_ACQUIRE_USE_GO`, `MERIDIAN_RUST_ROUTER`.
- Do not commit `.mrgbin` blobs.

## Recently verified

- Warm `MrgbinRouter` vs Python offline DE: **0.076 s vs 0.344 s** mean, Δ=0.
- Go DNS-pinned dial; mrgbin server; shortest `_turn_penalty` fix; MVT y-down decision.

## Active next

1. Opt-in `OfflineRoutingService` wire per `RUST_OFFLINE_ROUTER_WIRE.md` (geometry assembly).
2. Rate-limit reserve production review.
3. Coverage remains SQL-first.
4. Leave spool/LICENSE blocked.
5. Continue after compaction — skip full re-audit.
