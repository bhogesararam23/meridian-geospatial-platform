# GEO-0008 Worklog

## 2026-12-03 — start
- Verified base: main @ bf32935 clean; GEO-0007 complete locally
  (search core + 51k-doc pilot index verified, 365 tests green).
  origin/main is 9 commits behind — push at checkpoint per policy.
- Next migration 0010; next ADR 0013.

## 2026-12-03 — routing core implemented; incident + rebuild

- `meridian/routing/`: network topology builder, costing profiles
  (car/bicycle/pedestrian, estimated speeds honestly labelled),
  A* engine with turn penalties/restrictions, snap/matrix/isochrone/
  map-match service, FastAPI server, navigate maneuvers, TIGER
  shapefile reader, workflow stages (`routing_graph` pipeline).
- Migration 0010 applied: generations (single-active), nodes, edges
  (oneway tri-state, access tri-state, licence_domain per edge),
  turn restrictions.
- 12 unit tests + 10 DB integration tests (synthetic PostGIS grid).
- Delaware TIGER2025 build (3 counties): extract+topology completed —
  334,879 edges / 167,746 nodes (consistent with ~5,800 road-miles
  noded at ~32 m median edge length).

### Incident (disclosed)
- First run of `tests/test_routing_db.py` called `truncate_canonical()`
  which wiped ALL canonical tables — M5 pilot state (51,396 entities,
  rel-m5-pilot-01, 51,397-doc index) and the in-flight routing
  workflow were lost. Agent error; test now truncates routing tables
  only. Source archives survived content-addressed under
  `data/archive/`; full rebuild driven by
  `benchmarks/rebuild_m5_m6.py` (ingests → release → search_index →
  routing_graph). DB also lost when Docker Desktop stopped mid-run;
  stack restarted via `docker compose up -d`.

### Bugs found by DB tests (fixed)
- `ISOCHRONE_MAX_COST_S` typo → NameError in `isochrone()`.
- `map_match` candidate tuple index off-by-one.
- `routing_validate` recursive-SQL connectivity CTE timed out on the
  real graph → union-find largest-component stats now computed in
  `build_topology`.
- TIGER extract: `shapefile.POLYLINE` (no SHPT_ARC), content-keyed
  object-store puts, archive blob lookup via `blob_path`.
- Turn-restriction sign inverted (bearings clockwise from N).
