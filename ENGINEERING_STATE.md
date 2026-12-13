# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (`71b6976` → **~210** commits).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps (decoded-equivalent only today).
- Rebuild stale `meridian-acquire.exe` after Go source changes.
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433).
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- When recreating deploy tile, unset host `MERIDIAN_PG_DB` (shell overrides `.env.deploy`).

## Recently verified

- Deploy tile **host :8787** health OK; `smoke_tile_host_port.py`; tilesets=[] on deploy DB.
- Rust: tile-xy, simplify-rdp (retain Shapely), clip-polyline, bearing, filter-bbox.
- Go acquire **0.1.2** Range resume; `MERIDIAN_ACQUIRE_PARTIAL_DIR` → `partial_path`.
- refresh_snapshot coverage stage opt-in; append_points path retained.
- spool13 local Range smoke still OK; not activated.

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Browser smoke vs spool13 once a tileset is listed on host-mapped tile service.
3. Gateway reserve=8 ops trial (default stays 1).
4. Ops docs for `MERIDIAN_ACQUIRE_PARTIAL_DIR` on large HTTPS pulls.
5. Optional H3 polyfill only after licence review.
6. NDVI COG FFI only if profiled.
7. PITR / TLS drills.
8. Second road source admission.
9. LICENSE blocked.
10. Desktop/Tauri proposed-only.
11. WASM geometry prep proposed-only (clip/RDP/filter useful without GEOS).
12. After compaction: resume here — skip full re-audit.
13. Do not re-enable production flags casually.
14. Do not activate spool / add root LICENSE.
15. Keep discovering (search prefilter wiring, CAS, CI native command coverage).
