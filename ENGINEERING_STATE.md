# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (campaign on `main`; ~32
commits since recovery `ac03957`).

**CI (Campaign 02):** Canonical green through lifecycle / engine / coverage
SHAs; Go **0.1.13** pushed — confirm Native Go + Canonical on HEAD.
Do not re-audit the repository.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.13**).
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433) — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- `normalize_lon` uses `math.fmod`; along-track uses signed atan2.
- HPMS Facility Type one-way ≠ geometry orientation — do not invent yes/reverse.

## Recently verified (Campaign 02)

- Recovery: local HEAD matched `ac03957` / origin; no lost unpushed work.
- CI gate restored (Native deps, Registry BUILD 1.3, PG env isolation).
- Directionality + graph_qc structure validation; ROAD_SOURCE_DIRECTIONALITY.
- CAS GC protect-json / active-routing / read-range / integrity-audit / interrupted-put.
- mrgbin_publish; engine-batch; engine `route_nodes` uni/bi/ALT.
- Go worker **0.1.13** metrics + idempotency_key; ALT landmarks research; HPMS schema audit (**not admitted**).
- Coverage intel helpers + `coverage intel-summarize`; perf lab registry.
- Artifact lifecycle checklist; cas_ops_smoke range/audit.

## Active next (15)

1. Confirm Actions green on latest HEAD (Canonical queue may lag).
2. Owner spool activation vs 1.3 serving rebuild (no activate here).
3. Reserve=8 scratch trial (`ratelimit_reserve_trial.py --run-bench`).
4. Sample HPMS/ARNOLD extract + orientation/LRS column inventory (still not admit).
5. DE-scale ALT preprocess + query expansion vs bi-Dijkstra.
6. Go worker leases / per-source rate tokens (measure first).
7. PITR / TLS drills with evidence.
8. Tile serving rebuild under 1.3 (safe env; no activate).
9. Renderer profiling baseline.
10. Edge-fraction A* using ALT bound (parity suite first).
11. Wire integrity-audit into ops smoke / CI optional job.
12. ADR-0017 owner review.
13. LICENSE blocked.
14. Do not activate spool / add root LICENSE / flip production flags.
15. Keep discovering integrated subsystems.
