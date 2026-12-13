# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** `fca120caf3d1cffad0b1b2b97201ef0dddb2b9fa` (verify with `git rev-parse HEAD`).

**CI (Campaign 02):** Canonical / Registry / Docs / Native Geo / Native Go
green through earlier CI-gate SHAs; keep confirming Actions on latest
pushes. Do not re-audit the repository.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.12**).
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
- CI: Native Geo installs `requirements.txt`; Registry scoped; BUILD_VERSION **1.3**.
- CI: spool pilot pin + dsn isolation restore `MERIDIAN_PG_*`; Canonical green.
- Directionality model + package meta + graph_qc; ROAD_SOURCE_DIRECTIONALITY.md.
- CAS `gc_unreferenced` + `archive gc` + `--protect-json` + `--protect-active-routing`.
- Content-addressed `mrgbin_publish` (MRGBIN01); engine-batch CLI.
- Go worker **0.1.12** metrics control; Python bridge.
- Bidirectional Dijkstra + ALT landmarks (research) in `meridian-geo`.
- HPMS schema audit module (**not admitted**); orientation blocker documented.

## Active next (15)

1. Confirm Actions green on HEAD `fca120c` (and follow-on pushes).
2. Owner spool activation vs 1.3 serving rebuild (no activate here).
3. Reserve=8 scratch trial (`ratelimit_reserve_trial.py --run-bench`).
4. Sample HPMS/ARNOLD extract + orientation/LRS column inventory (still not admit).
5. Wire `mrgbin_publish` into generation stats when export runs against pilot.
6. DE-scale ALT preprocess + query expansion bench vs bi-Dijkstra.
7. Go worker leases / per-source rate tokens (measure first).
8. PITR / TLS drills with evidence.
9. Tile serving rebuild under 1.3 (safe env; no activate).
10. Renderer profiling baseline.
11. Edge-fraction A* using ALT bound (parity suite first).
12. ADR-0017 owner review.
13. LICENSE blocked.
14. Do not activate spool / add root LICENSE / flip production flags.
15. Keep discovering integrated subsystems.
