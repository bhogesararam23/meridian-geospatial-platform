# GEO-0008/0009 M6 — Routing & Navigation Benchmarks (dev-grade)

Date: 2026-12-03 (re-run after GEO-0009 correctness work). Corpus:
Delaware TIGER/Line roads pilot — routing graph generation
`8bfb4d19-fbca-460b-a47a-78735c7d1109` (rebuild of `e8a3919a…` after
the GEO-0008 test-incident wipe): **167,746 nodes / 334,879 edges**,
largest weakly-connected component 99.93%, `licence_domains=['open']`,
`oneway='unknown'` on all edges (TIGER carries no direction attribute —
routed both ways under disclosed exploratory assumption, GEO-0009 A2).

All timings: single-node dev Postgres 16 + PostGIS 3.4
(`127.0.0.1:55432`, Docker), warm shared_buffers, Python 3.11,
`RoutingService` in-process (same code path as the FastAPI server).

## Request latency (median of n, warm graph cache)

| operation | input | n | median |
|---|---|---|---|
| route | car, Wilmington→Dover ~45 km, 1 leg | 5 | **1,430 ms** |
| route | pedestrian, same OD | 5 | 1,516 ms |
| route | car, ~40 m hop | 5 | 827 ms |
| route | cold (first call, graph load) | 1 | 8,970 ms |
| matrix | 5×5 = 25 cells, car | 3 | 7,910 ms |
| nearest | 2 km snap radius | 10 | 460 ms |
| isochrone | car, 15-min budget | 3 | 642 ms |
| map-match | 20-pt trace, Viterbi/HMM ≤50 pts | 2 | 8,009 ms |

Offline package (`data/local/delaware.mrgpkg.json.gz`, 15.5 MB gzip):
payload load + spatial index **8.1 s** one-time; first route (incl.
profile graph build) 3.2 s; steady-state route ≈ online ± snapping
cost. Export wall time ~90 s for the full state.

## Correctness spot checks (real data)

- **route** Wilmington (-75.55, 39.75) → Dover (-75.52, 39.16):
  online 84,564.6 m / 5,918.5 s; offline package 84,551 m / 5,918 s
  (13 m delta = documented planar-vs-geodesic snapping). 452–467
  maneuvers with TIGER street names; warnings carry speed-estimate,
  access-incomplete, and direction-unknown disclosures.
- **matrix** 2×2: Wilm→Dover ≈ 98 min, Wilm→Newark ≈ 24 min —
  plausible vs straight-line distances.
- **isochrone** 10-min car: thousands of reached edges/nodes, response
  declares `geometry_kind='network_reachability'` (not a surveyed
  polygon).
- **map-match** sparse trace: honestly reports `quality='degraded'`,
  `method='viterbi-hmm'` for ≤50 points, `greedy` beyond.
- **offline parity** (GEO-0009 C): same OD via package → distance
  within 0.02% of online; `offline:true` + package sha256 + planar-snap
  warning on every response.

## Test evidence

- `tests/test_routing.py` — 13 unit tests (topology noding, grade
  separation, oneway, turn restrictions, dead-end u-turn, same-edge
  incl. oneway-detour regression, profiles, access, Dijkstra).
- `tests/test_routing_db.py` — 14 PostGIS integration tests on the
  synthetic grid (scratch DB only, `meridian_test`).
- `tests/test_routing_package.py` — 15 package tests (pure-Python
  round-trip + DB export/verify/tamper/bbox/parity).
- **41 routing tests green** on `meridian_test`, 2026-12-03.
- Renderer: 29/29 node tests (`renderer/`), route overlay + routing
  panel verified against live API shape.

## Known limitations (honest)

- Speeds are road-class estimates (TIGER has no speed limits);
  `maxspeed_kmh` override honoured when a source provides it.
- `oneway='unknown'` everywhere in the TIGER pilot — both-direction
  routing is an exploratory assumption, disclosed per response.
- No turn restrictions in TIGER pilot (0 exported); engine supports
  them and they are exercised in tests.
- matrix/isochrone Dijkstra ignores turn *restrictions* (penalties
  only) — slight over-connectivity, documented.
- `alternatives` parameter accepted but returns single best route —
  disclosed in warnings.
- Antimeridian-spanning routes unsupported (Web-Mercator renderer and
  planar offline snapping share the limit).
- map-match >50 points uses greedy fallback (disclosed via `method`).
