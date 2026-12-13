# Engineering state

**Updated:** 2026-12-13 (Campaign 02 recovery).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (campaign on `main`; do not re-audit).

**CI (Campaign 02):** Canonical / Registry / Docs / Native Geo / Native Go
green through `e071b88` / `3ca4053` (worker). Later: engine-batch CLI,
gc_protect, Go worker Python bridge. Keep discovering.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.11**).
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433) — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- `normalize_lon` uses `math.fmod`; along-track uses signed atan2.

## Recently verified (Campaign 02)

- Recovery: local HEAD matched `ac03957` / origin; no lost unpushed work.
- CI: Native Geo installs `requirements.txt` (psycopg, MVT); Registry scoped; BUILD_VERSION assert **1.3**.
- CI: spool pilot pin + dsn isolation restore `MERIDIAN_PG_*` (port **and** password); Canonical **green** on `a5731a0`.
- Directionality model + package meta + graph_qc; ROAD_SOURCE_DIRECTIONALITY.md.
- CAS `gc_unreferenced` (dry-run default) + CLI `archive gc`.
- Content-addressed `mrgbin_publish` (MRGBIN01).
- Prior: SCC/degrees/corridor/overlaps/CAS smoke/reserve trial tooling.

## Active next (15)

1. Confirm Canonical/Native green on latest HEAD after GC/mrgbin commits.
2. Owner spool activation vs 1.3 serving rebuild (no activate here).
3. Reserve=8 scratch trial (`ratelimit_reserve_trial.py --run-bench`).
4. Second road source licence evaluation (no admit without ADR).
5. Wire `mrgbin_publish` into export pipeline + generation stats.mrgbin.
6. Native engine facade consolidating kernels (batch API, not more CLIs).
7. Go persistent worker / bounded concurrency (measure first).
8. PITR / TLS drills with evidence.
9. Tile serving rebuild under 1.3 (safe env; no activate).
10. Renderer profiling baseline.
11. Artifact GC protect-set from active tilesets/routing keys.
12. ADR-0017 owner review.
13. LICENSE blocked.
14. Do not activate spool / add root LICENSE / flip production flags.
15. Keep discovering integrated subsystems.
