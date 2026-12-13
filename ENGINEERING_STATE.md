# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `8a98321` when written — prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → **62 commits**.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (Rust y-down convention decided).
- Do not enable production flags without review:
  `MERIDIAN_ROUTING_FROM_PACKAGE`, `MERIDIAN_ACQUIRE_USE_GO`, `MERIDIAN_RUST_ROUTER`.
- Do not commit `.mrgbin` blobs.

## Recently verified

- Warm MrgbinRouter vs Python offline DE: **0.076 vs 0.344 s**, Δ=0.
- Rust route JSON now includes **segments** (f0/f1) for geometry assembly.
- Go DNS pin; mrgbin server; shortest turn_penalty fix.

## Active next

1. Python helper: assemble_route from Rust segments + OfflineRoutingService opt-in.
2. Rate-limit reserve production review.
3. Coverage SQL-first.
4. Leave spool/LICENSE blocked.
5. Continue after compaction — skip full re-audit.
