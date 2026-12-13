# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** `fd57700` — verify with `git rev-parse HEAD` (`71b6976` → **~276** commits).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.6**).
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433).
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/resample/cross-track/PIP/grid-stats Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R=6371000 vs routing R=6371008.8 (ADR-0017 **proposed**).
- Do not replace offline planar snap with sphere XT based on mid-lat Δ alone (high-lat Δ≈99 m).
- grid-stats CLI: encode missing samples as JSON `null` (not NaN tokens).

## Recently verified (this continuation)

- Rust sphere + PIP + grid-stats (65 cargo tests); Go acquire **0.1.6**.
- Analytic radius_bbox in reverse-geocode; ADR-0017 proposed.
- snap_planar_vs_sphere; CURRENT/TARGET docs reconciled for native crates.

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Browser smoke vs spool13 once a tileset is listed.
3. Gateway reserve=8 ops trial (default stays 1).
4. Ops: `head_url` + `partial_path` + verify/stat/list_blobs on large pulls.
5. Optional H3 polyfill only after licence review.
6. Native FFI only if profiled.
7. PITR / TLS drills.
8. Second road source admission.
9. LICENSE blocked.
10. Owner review of ADR-0017 (Earth radii).
11. Desktop/Tauri proposed-only.
12. WASM geometry prep proposed-only.
13. After compaction: resume here — skip full re-audit.
14. Do not activate spool / add root LICENSE / flip production flags.
15. Keep discovering (CAS, high-lat snap product path, more infra).

