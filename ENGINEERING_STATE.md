# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~58 commits since `ac03957`).

**CI:** Canonical **success** on digraph CLI smoke (`eb5730c`); Native Geo
**success** on digraph modes (`324d74e`). Confirm latest. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.13** local).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- HPMS Facility Type one-way ≠ geometry orientation — do not invent yes/reverse.
- TLS/PITR: config files alone ≠ complete (need handshake / drill evidence).
- Digraph CLI wall on small grids is spawn-dominated — warm in-process for claims.
- No fake global graph coverage; partition helper is research-only.

## Recently verified (Campaign 02)

- CI gate; directionality; GC; mrgbin CAS; engine uni/bi/ALT; **103** cargo tests.
- Go **0.1.13** metrics + idempotency; digraph CLI modes + verify_native_cli.
- Coverage intel Q&A; perf lab; renderer decode; COG scale/offset.
- Artifact lifecycle + catalogue GC protect; TLS/PITR probes; TileSpool resume.
- Turn QC; reserve analytics; geographic quadrant partition report.

## Active next (15)

1. Confirm Actions green on HEAD.
2. Owner spool vs 1.3 serving rebuild (no activate).
3. Reserve=8 scratch trial on meridian_test.
4. HPMS sample + orientation/LRS inventory (not admit).
5. DE-scale ALT preprocess in-process; DE quadrant border measurement on real nodes.
6. Go durable leases across restarts.
7. Actual PITR drill + TLS handshake evidence.
8. Tile serving rebuild under 1.3 (safe env).
9. Renderer GPU/draw profile beyond CPU decode.
10. Edge-fraction A* + ALT bound parity.
11. Optional CI for cas_ops_smoke / probes.
12. ADR-0017 owner review.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
