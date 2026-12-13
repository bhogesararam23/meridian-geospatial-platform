# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (campaign continues on `main`; do not re-audit).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.10**).
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433).
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/resample/cross-track/PIP/grid-stats/aggregate-cells/rhumb/sphere-area/densify/tile-bounds/coords-aabb/expand-bbox/interpolate/filter-radius/densify-rhumb/final-bearing/midpoint/filter-boxes/normalize-lon/interpolate-rhumb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R=6371000 vs routing R=6371008.8 (ADR-0017 **proposed**).
- Do not replace offline planar snap with sphere XT based on mid-lat Δ alone (high-lat Δ≈99 m; polar75 Δ≈253 m; polar_diag Δ≈916 m).
- grid-stats CLI: encode missing samples as JSON `null` (not NaN tokens).
- Coverage aggregate-cells: retain SQL/`append_points` (Python in-process beats Rust CLI spawn @50k).
- Along-track uses **signed atan2** (acos-only form broke behind-start clamp).
- `normalize_lon` uses `math.fmod` (Rust float-mod); do not use Python `%` (flips −180→+180).

## Recently verified (this continuation)

- Haversine vs Vincenty bench (ADR-0017 evidence; ranking unchanged).
- Signed along-track + closest_on_segment + interpolate_geodesic/rhumb (+ CLI/parity).
- Go acquire **0.1.10** `has_blob` + `purge_tmp` + Python bridges + archive CLIs.
- densify_rhumb + filter_points_in_radius (optional bbox prefilter **~16×** @50k; Rust `*_ex` + CLI `--prefilter`) /aabb/boxes + final_bearing + geodesic_midpoint + coords_aabb + polyline_length_m + normalize_lon + haversine_batch_m.
- Gateway: drop stale reservation buckets; reservation_snapshot in reserve bench.
- densify geodesic vs rhumb bench; CI parity extended; verify_native_cli extended.
- Polar snap: polar75 Δ≈253 m; polar_diag Δ≈916 m — planar offline retained.
- CAS ops smoke (`scripts/cas_ops_smoke.py`) put/has/stat/list/purge + optional Go has.
- Rust `overlaps_any` + `Aabb::intersects` + CLI; filter AABB/boxes property tests.
- Reserve trial ops checklist (`scripts/ratelimit_reserve_trial.py`); default reserve stays 1.
- CAS ops smoke (`scripts/cas_ops_smoke.py`) put/has/stat/list/purge + optional Go has.
- Graph SCC: iterative Tarjan `--directed`; DE SCC≡undirected (36 / 99.93%); tiny oneway parity.
- Graph degrees: DE `directed_arcs==2×edges` — TIGER `oneway=unknown` → byte 0 (both); expected.
- `corridor_aabb_geodesic` densify→AABB (GC poleward bulge on constant-lat chords).
- Rust lib tests: **96+**; CURRENT ENGINES.md / STORAGE.md native + CAS tables.

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Browser smoke vs spool13 once a tileset is listed.
3. Gateway reserve=8 ops trial on scratch (default stays 1) — use `scripts/ratelimit_reserve_trial.py --run-bench`.
4. Ops: CAS verify/has/purge/list/inventory on large pulls (`scripts/cas_ops_smoke.py`).
5. Optional H3 polyfill only after licence review.
6. Native FFI only if profiled.
7. PITR / TLS drills.
8. Second road source admission.
9. LICENSE blocked.
10. Owner review of ADR-0017 (Earth radii; Vincenty evidence recorded).
11. Desktop/Tauri proposed-only.
12. WASM geometry prep proposed-only.
13. After compaction: resume here — skip full re-audit.
14. Do not activate spool / add root LICENSE / flip production flags.
15. Keep discovering (more kernels, infra, verification).
