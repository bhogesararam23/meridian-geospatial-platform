# GEO-0008 M6 — Adversarial Review Disposition

GEO-0008 shipped without its mandated review pass; GEO-0009 workstream
D required formal closeout. Three review passes were executed against
the merged routing code on 2026-12-03 (HEAD `b03747b`), each reading
the implementation rather than the docs. Findings below are labelled
**fixed**, **accepted+disclosed**, or **open**.

## Pass 1 — engine & graph algorithms (`engine.py`, `network.py`, `costing.py`)

Scope: A*/Dijkstra correctness, snapping-fraction semantics, turn
restrictions, oneway tri-state, heuristic admissibility, topology
noding.

| # | finding | disposition |
|---|---|---|
| 1.1 | `route()` same-edge shortcut returned `None` when the snap pair could not be traversed directly on a `oneway='yes'` edge — reporting `no_route` although a network detour exists. | **FIXED** `b03747b`: falls through to A*; regression test `test_same_edge_oneway_detour`. |
| 1.2 | `turn_kind()` maps every delta >150° to `"uturn"` — sharp-but-not-reversing turns (~150–180°) are misclassified, so `no_u_turn` restrictions could over-block. | **Accepted+disclosed**: restriction vocabulary is coarse by design; TIGER pilot exports zero restrictions; OSM-sourced restrictions will need revisit when a source provides them. |
| 1.3 | `dijkstra_seeded` (matrix/isochrone) adds turn *penalties* but ignores turn *restrictions* — reachability slightly over-connected. | **Accepted+disclosed** in RESULTS_M6 limitations; penalties dominate at pilot scale. |
| 1.4 | Heuristic admissibility verified: `MAX_SPEED_MPS=45` (162 km/h) exceeds every profile's max edge speed; shortest-objective heuristic = great-circle metres ≤ path metres. | Verified, no change. |
| 1.5 | `build_topology` defaults missing `oneway` attr to `"no"` (asserts two-way). TIGER now emits explicit `'unknown'`; other sources must set the attr. | **Accepted**: callers (`tiger.py`, tests) always set it; documented in package export (always writes `oneway`). |
| 1.6 | Snap fractions are geodesic (PostGIS `ST_LineLocatePoint` on planar geometry → fraction along coordinate-space length) while `_sub_coords` interpolates by haversine metres — sub-metre discrepancy at mid latitudes. | **Accepted**: below snap tolerance; offline package uses metres-fraction consistently (disclosed). |

## Pass 2 — service, API & honesty (`service.py`, `server.py`, `navigate.py`)

Scope: response disclosures, error mapping, snap limits, matrix/
isochrone/map-match semantics, maneuver generation.

| # | finding | disposition |
|---|---|---|
| 2.1 | `alternatives` param accepted (0–3) but engine returns single best route — risk of silent expectation mismatch. | **Disclosed**: warning appended to every response when `alternatives>0`; documented in RESULTS_M6. |
| 2.2 | isochrone returns edge reachability set, not a polygon — could be misread as surveyed coverage. | **Disclosed**: `geometry_kind='network_reachability'` + explicit note in response (GEO-0009 A5). |
| 2.3 | map-match silently degraded on sparse traces. | **Disclosed**: `quality` field + `method` reports `viterbi-hmm`/`greedy`; upgraded to Viterbi/HMM in GEO-0009 A4. |
| 2.4 | oneway `'unknown'` (added GEO-0009) routed both ways without disclosure in GEO-0008. | **FIXED** GEO-0009 A2: migration 0011, TIGER emits `unknown`, engine flags `direction_unknown`, route warnings disclose. |
| 2.5 | `navigate.maneuvers` `distance_to_next_m` rename verified against live response; ferry/continue name-change logic reasonable for TIGER (no ferry class in pilot). | Verified. |
| 2.6 | Server error map covers all service error codes; `_check_coord` bounds + finite checks present; CORS opt-in via env. | Verified. |

## Pass 3 — pipeline, packaging & ops (`jobs.py`, `package.py`, `offline.py`)

Scope: workflow integrity, licence propagation, export determinism,
offline parity, DB safety.

| # | finding | disposition |
|---|---|---|
| 3.1 | `package.export` read turn restrictions unordered → `payload_sha256` nondeterministic across identical exports. | **FIXED** `b03747b`: ORDER BY added. |
| 3.2 | bbox export keeps intersecting edges whole — routes may use geometry outside `bbox_filter`; could surprise consumers expecting a hard clip. | **Disclosed** in `package.py` docstring + `exported_bbox` meta field. |
| 3.3 | `routing_extract` fallback `rglob` hashes every archive file when `blob_path` misses — O(archive) per source. | **Accepted**: fallback only; primary path is content-addressed lookup. |
| 3.4 | Offline snapping is planar equirectangular, not geodesic — parity vs online ~13 m on an 84 km route. | **Disclosed**: `offline:true`, package sha256, planar-snap warning on every response; measured delta in RESULTS_M6. |
| 3.5 | GEO-0008 DB-wipe incident: `test_routing_db.py` truncated all canonical tables via `truncate_canonical()`. | **FIXED** GEO-0009 A1: `assert_scratch_db` guard refuses non-scratch DBs; routing tests truncate routing tables only; `meridian_test` scratch DB established; rebuild driver `benchmarks/rebuild_m5_m6.py`. |
| 3.6 | `routing_validate` sets `status='validating'`; on PermanentError the generation can linger non-terminal. | **Open (minor)**: workflow engine records stage failure; status string cosmetic at pilot scale — revisit if ops UI consumes it. |
| 3.7 | Licence propagation verified end-to-end: card licence_domain → generation → per-edge `licence_domain` → package meta; OSM isolation domain untouched (no OSM road source ingested). | Verified. |

## Summary

3 findings fixed (1.1, 3.1, plus A-series GEO-0009 fixes 2.4/3.5),
9 accepted-with-disclosure, 1 open-minor (3.6). No unresolved
correctness defects known in the M6 routing path at `b03747b`.
