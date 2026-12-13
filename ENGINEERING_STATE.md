# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~84 commits since `ac03957`).

**CI:** Native Geo **success** on edge-fraction ALT bench (`dd9365e`).
Canonical green through overlay helpers. Confirm latest HEAD. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.14** local).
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
- Digraph CLI wall spawn-dominated; undirected grid: uni beats bi/ALT.
- **DE mrgbin ALT (nodes):** settled **0.16×** uni; bi **0.95×**; cost parity.
- **DE edge-fraction ALT:** cost equal 8/8; with f-prune query wall **~0.05×** Dijkstra (0.028 s vs 0.57 s).
- No fake global graph coverage; DE border **0.078%**; stitch equal=10; MRGOVL01 local CAS `7e405fef…`.

## Recently verified (Campaign 02)

- CI gate; directionality + uncertainty; GC concurrent-put; mrgbin CAS.
- Go **0.1.14** + file leases + worker-batch lease skip.
- DE partition stitch; ADR-0018 proposed; MRGOVL01 overlay publish (local).
- DE node ALT + edge-fraction ALT parity benches; renderer draw-budget.
- HPMS orientation inventory (not admitted).

## Active next (15)

1. Confirm Actions green on `787f48c`+.
2. Owner spool vs 1.3 serving rebuild (no activate).
3. Reserve=8 scratch when meridian_test is reachable (probe hung earlier).
4. ~~Edge-fraction ALT f-prune~~ done (~20×); add settled counts next.
5. Landmark table RSS measurement.
6. ADR-0018 owner acceptance.
7. Actual PITR drill + TLS handshake evidence.
8. Tile serving rebuild under 1.3 (safe env).
9. GPU timing beyond draw-budget CPU estimate.
10. ADR-0017 owner review.
11. Cross-host acquire leases (file leases are co-located FS only).
12. Catalogue registration for MRGOVL01 + partition set digests.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
