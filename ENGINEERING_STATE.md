# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** `3121bbf` — verify with `git rev-parse HEAD` (`71b6976` → **~232** commits).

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
- Do not replace coverage XYZ cells with geohash (DE: z11≈72 vs gh p6≈14k).
- When recreating deploy tile, unset host `MERIDIAN_PG_DB` (shell overrides `.env.deploy`).
- Terrain Horn slope/aspect Rust is research-only; COG `terrain_derivative` stays numpy.

## Recently verified (this continuation)

- Rust: tile-xy, RDP, clip, bearing, filter-bbox, geohash (+roundtrip), split-bbox, terrain-slope/aspect.
- Go acquire **0.1.3**: Range `partial_path`, `head_url` (+ETag), `MERIDIAN_ACQUIRE_PARTIAL_DIR`.
- Search antimeridian-wrapping viewboxes (`bboxutil` + retrieve/rank).
- Gateway lifespan; `/v1/system/version` native acquire probe.
- Deploy tile host :8787 health; refresh coverage stage opt-in.
- Evidence: retain Shapely for simplify; retain XYZ for coverage cells.

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Browser smoke vs spool13 once a tileset is listed on host-mapped tile service.
3. Gateway reserve=8 ops trial (default stays 1).
4. Ops: pair `head_url` + `partial_path` on large HTTPS pulls.
5. Optional H3 polyfill only after licence review.
6. Hillshade Rust kernel or NDVI COG FFI only if profiled.
7. PITR / TLS drills.
8. Second road source admission.
9. LICENSE blocked.
10. Desktop/Tauri proposed-only.
11. WASM geometry prep proposed-only.
12. After compaction: resume here — skip full re-audit.
13. Do not re-enable production flags casually.
14. Do not activate spool / add root LICENSE.
15. Keep discovering (CAS, routing, more raster/infra).
