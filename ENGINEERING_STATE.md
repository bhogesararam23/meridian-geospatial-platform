# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign `71b6976` → 64+ commits).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (Rust y-down convention decided).
- Do not enable production flags without review:
  `MERIDIAN_ROUTING_FROM_PACKAGE`, `MERIDIAN_ACQUIRE_USE_GO`,
  `MERIDIAN_RUST_ROUTER` + `MERIDIAN_MRGBIN`.
- Do not commit `.mrgbin` blobs.

## Recently verified

- `OfflineRoutingService` opt-in Rust route search + Python geometry assemble.
- Warm MrgbinRouter ~4.5× vs Python; DE corridor Δ=0; Go DNS pin; MVT y-down.

## Active next

1. Gateway/HTTP path disclosure when rust router opted in.
2. Rate-limit reserve production review.
3. Coverage SQL-first.
4. Leave spool/LICENSE blocked.
5. Continue after compaction — skip full re-audit.
