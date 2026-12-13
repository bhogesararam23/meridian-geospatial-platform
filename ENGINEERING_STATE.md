# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (`71b6976` → **~200** commits).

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

- spool13/spool13r `b33c8ed0…`; local Range smoke; deploy tile **host :8787** health OK (tilesets=[] on deploy DB).
- Rust bearing + nodes; DE corridor Δ0; opt-in offline loads nodes.
- Go acquire **0.1.2** Range resume (`partial_path`); coverage refresh opt-in stage.
- Rust `tile-xy`, `simplify-rdp` (retain Shapely), `clip-polyline` AABB (Shapely parity).
- `scripts/smoke_tile_host_port.py`; `verify_native_cli` includes tile-xy/simplify.

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Browser smoke vs spool13 once a tileset is listed on the host-mapped tile service (deploy DB currently empty).
3. Gateway reserve=8 ops trial (default stays 1).
4. Wire Python acquire bridge to pass `partial_path` for large HTTPS resumes.
5. Optional H3 polyfill only after licence review.
6. NDVI COG FFI only if profiled.
7. PITR / TLS drills.
8. Second road source admission.
9. LICENSE blocked.
10. Desktop/Tauri proposed-only.
11. WASM geometry prep proposed-only (clip/RDP useful without GEOS).
12. After compaction: resume here — skip full re-audit.
13. Do not re-enable production flags casually.
14. Do not activate spool / add root LICENSE.
15. Keep discovering (search, CAS, Go acquire bridge wiring).
