# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~35 commits since `ac03957`).

**CI:** Canonical green through mid-campaign SHAs; Native Go green on
**0.1.13** (`6c63bca`). Confirm Actions on latest HEAD. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.13**).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- HPMS Facility Type one-way ≠ geometry orientation — do not invent yes/reverse.

## Recently verified (Campaign 02)

- CI gate restored; directionality; GC protect; mrgbin CAS; engine-batch.
- Bidirectional Dijkstra + ALT research; HPMS schema audit (**not admitted**).
- CAS read_range / integrity_audit / lifecycle checklist / cas_ops_smoke.
- Go worker **0.1.13** metrics + idempotency_key.
- Coverage intel-summarize; perf lab registry; renderer decode microbench.
- COG scale/offset/nodata + window_stats helpers.

## Active next (15)

1. Confirm Actions green on HEAD `347935f`+.
2. Owner spool vs 1.3 serving rebuild (no activate).
3. Reserve=8 scratch trial.
4. HPMS sample extract + orientation/LRS inventory (not admit).
5. DE-scale ALT preprocess bench vs bi-Dijkstra.
6. Go per-source rate tokens / leases across restarts.
7. PITR / TLS drills with evidence.
8. Tile serving rebuild under 1.3 (safe env).
9. Renderer GPU/draw profile beyond CPU decode.
10. Edge-fraction A* + ALT bound parity.
11. Optional CI job for cas_ops_smoke.
12. ADR-0017 owner review.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
