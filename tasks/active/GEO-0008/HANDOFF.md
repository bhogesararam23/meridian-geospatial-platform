# GEO-0008 M6 — Handoff (closed by GEO-0009 workstream D)

## State at closeout

- Branch `main`, HEAD `b03747b` (pushed to origin).
- GEO-0008 implemented the full M6 routing stack; GEO-0009 workstreams
  A–C closed its outstanding commitments (correctness fixes, renderer
  integration, offline packages, this handoff + reviews + benchmarks).
- Delaware TIGER pilot graph **active**: generation
  `8bfb4d19-fbca-460b-a47a-78735c7d1109`, 167,746 nodes / 334,879 edges,
  99.93% largest component, `licence_domains=['open']`.
- M5 pilot state intact post-rebuild: 51,246 entities,
  `rel-m5-pilot-01` active, search index verified (17/17 hit@1).

## What exists

| area | location |
|---|---|
| topology builder | `meridian/routing/network.py` |
| costing profiles | `meridian/routing/costing.py` (car/bicycle/pedestrian, estimated speeds disclosed) |
| engine (A*/Dijkstra/HMM support) | `meridian/routing/engine.py` |
| online service | `meridian/routing/service.py` |
| FastAPI server | `meridian/routing/server.py` (`:8791`, `/v1/routing/*`) |
| maneuvers | `meridian/routing/navigate.py` |
| TIGER reader | `meridian/routing/tiger.py` |
| build pipeline | `meridian/routing/jobs.py` (`routing_graph` workflow) |
| offline packages | `meridian/routing/package.py` + `offline.py` (`.mrgpkg.json.gz`) |
| migrations | `0010_routing.sql`, `0011_routing_oneway_unknown.sql` |
| rebuild driver | `benchmarks/rebuild_m5_m6.py` |
| benchmarks | `benchmarks/RESULTS_M6.md` |
| reviews | `tasks/active/GEO-0008/REVIEWS.md` (3 passes, dispositioned) |

## Verification evidence

- 41 routing tests green on scratch `meridian_test`
  (`MERIDIAN_PG_PASSWORD=dev-local-only MERIDIAN_PG_PORT=55432
  MERIDIAN_PG_DB=meridian_test python -m pytest tests/test_routing*.py`).
- Real-data route/matrix/isochrone/nearest/map-match verified on the
  Delaware graph (see RESULTS_M6.md for latencies and disclosures).
- Offline package: full-state export 15.5 MB, verify ok, route parity
  within 0.02% of online.
- Renderer route UI (`renderer/`) consumes `/v1/routing/route` live;
  29/29 renderer node tests pass.

## Known limitations (carried forward)

- Estimated speeds only (TIGER has none); direction unknown on all
  pilot edges (disclosed per response); zero turn restrictions in
  pilot; alternatives stub disclosed; antimeridian unsupported;
  map-match >50 pts greedy; matrix/isochrone ignore turn restrictions.
- Single-node dev Postgres; graph load ~9 s cold per profile/objective
  (in-process cache mitigates).

## Next actions

- M7 (GEO-0009) continues: raster/terrain engine, style spec v2,
  integrated app — see `tasks/active/GEO-0009/TASK.md`.
- OSM road source (when legally cleared, ADR-0008 L1–L12) would
  populate real oneway/access/turn-restriction data and replace the
  `unknown` disclosures.
