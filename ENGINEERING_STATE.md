# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign `71b6976` → 57+ commits).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity.
- Do not enable production flags (`MERIDIAN_ROUTING_FROM_PACKAGE`,
  `MERIDIAN_ACQUIRE_USE_GO`, `MERIDIAN_RUST_ROUTER`) without review.
- Do not commit `.mrgbin` blobs.

## Recently verified

- Warm `MrgbinRouter` vs Python offline DE: mean route **0.076 s vs 0.344 s**, Δ=0.
- Go DNS-pinned HTTPS dial; mrgbin server; shortest turn_penalty fix.

## Active next

1. Optional opt-in wire of `MrgbinRouter` behind `OfflineRoutingService` (design + ADR).
2. MVT y-convention production decision.
3. Rate-limit reserve production review.
4. Coverage measure-then-Rust.
5. Leave spool/LICENSE blocked.
6. Continue after compaction — skip full re-audit.
