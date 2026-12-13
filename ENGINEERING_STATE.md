# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `8dc20a2` when written — prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → **65 commits**.

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (Rust y-down decided).
- Do not enable production flags without review:
  `MERIDIAN_ROUTING_FROM_PACKAGE`, `MERIDIAN_ACQUIRE_USE_GO`,
  `MERIDIAN_RUST_ROUTER` + `MERIDIAN_MRGBIN`.
- Do not commit `.mrgbin` blobs.
- Do not re-do MVT “4 features” audit (FeatureCollection key-count bug).

## Recently verified

- OfflineRoutingService opt-in Rust search + Python assemble (`test_offline_rust_optin`).
- Warm MrgbinRouter ~4.5×; DE corridor Δ=0; Go DNS pin; shortest turn_penalty fix.

## Active next (15)

1. Document router field on HTTP `/v1/routing/route` when package+rust opted in.
2. Rate-limit reserve production review / default policy ADR.
3. Coverage SQL-first (no Rust until measured).
4. Larger-N warm server amortization bench.
5. Turn-restriction encoding (DE has 0 today).
6. Go acquire redirect-hop IP re-pin audit vs Python.
7. MVT partition worker dual-run harness (Python vs Rust y-down).
8. Search haversine FFI only if profiled hotspot.
9. Spool remains inactive.
10. LICENSE remains blocked.
11. PITR / TLS drills.
12. Second road source admission.
13. Desktop/Tauri stays proposed-only.
14. Update `docs/current/ENGINES.md` CURRENT for mrgbin opt-in.
15. Continue discovering — skip full re-audit after compaction.
