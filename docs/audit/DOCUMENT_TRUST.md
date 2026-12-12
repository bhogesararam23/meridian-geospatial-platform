# Documentation trust audit

**Purpose:** Say which existing documents a new engineer can trust, and which ones describe an earlier plan.

**Last verified:** 2026-12-13, against `1528af6`.

**Method:** Compared document claims with `meridian/`, `db/migrations/`, `decisions/adr/`, and the GEO-0013 worklog. Documents were not rewritten in place when they are historical records.

## Accurate enough to maintain

| Document | Why |
| --- | --- |
| `AGENTS.md` | Still the operating rules: `main`, small commits, no silent ADR changes, no truncating the pilot. |
| `decisions/adr/ADR-0008-osm-licence-domain.md` | OSM stays in its own licence domain. `ReleaseService._check_gates_sql` still rejects a release that mixes `osm` with another domain. |
| `decisions/adr/ADR-0012-search-backend-postgres-native.md` | Search is Postgres (`meridian/search/`). No OpenSearch client is imported. |
| `decisions/adr/ADR-0013-routing-engine-meridian-native.md` | `RoutingGraph.load` reads `routing_nodes` / `routing_edges` and runs A* in process. |
| `decisions/adr/ADR-0016-tile-build-spatial-reads.md` | Tile reads use Web Mercator parent cells at zoom 3. `meridian/tile/spatial.py` implements `SPATIAL_SCHEME`. |
| `tasks/active/GEO-0013/WORKLOG.md` | Dates, SHAs, and command results for the data-plane work. Treat it as a lab notebook, not a product spec. |

## Partially accurate

| Document | What is stale |
| --- | --- |
| `README.md` | The stack description matches the code through M8. It does not mention the GEO-0013 spool candidate, the SQL licence gate, or the local 51,246-entity pilot versus the 114,631-entity regional load. |
| `PROJECT_STATUS.md` | Agreed direction is still the direction. The "immediate priorities" list still says the canonical model is only drafted. Migration `db/migrations/0001_canonical_core.sql` already creates `entities`, `assertions`, `observations`, and `geometry_versions`. |
| `docs/roadmap/ROADMAP.md` | Milestone order is still a fair map of the packages. The M9 paragraph says the ADR-0016 pilot rebuild was not measured. `tasks/active/GEO-0013/WORKLOG.md` and `benchmarks/results/tile_spool_candidate.json` record a later measured build. |
| `docs/architecture/SYSTEM_ARCHITECTURE.md` | The five planes match the package split. It still calls Postgres+PostGIS a candidate and several interfaces "proposed" after those interfaces exist. |
| `docs/architecture/PUBLIC_API.md` | The `/v1` gateway exists. Confirm a field against `meridian/gateway/server.py` before treating a sample body as current. |
| ADR headers that say `proposed` while code exists | See [ADR_AUDIT.md](../current/ADR_AUDIT.md). The header was not rewritten in this audit. |

## Outdated or contradictory if read as the present

| Document | Contradiction |
| --- | --- |
| `docs/MERIDIAN_MASTER_PROJECT_REPORT_v0.1.md` | Blueprint. It describes intended planes and engines. It is not a status report. |
| `PROJECT_STATUS.md` technical-candidates list | Calls MVT/PMTiles and the renderer "candidates". ADR-0010 and ADR-0011 record those choices, and `meridian/tile/` plus `renderer/` implement them. |
| `docs/roadmap/ROADMAP.md` entity counts | 13.5 million staged features and 114,631 entities belong to the earlier regional database, not to the local pilot's 51,246 entities. |

## Unsupported if stated as global coverage

No document in this audit should be read as claiming a worldwide road graph, a worldwide DEM, or a complete gazetteer. The local pilot search index and the Delaware TIGER routing generation are regional. OSM remains isolated.

## Missing from the older set

The older documents do not record, in one place:

- The SQL licence gate in `ReleaseService._check_gates_sql`.
- The batched GeoJSON path and the refusal of in-memory Parquet/GeoPackage above `MERIDIAN_RELEASE_FULL_STATE_MAX`.
- Disk spooling of tile features and on-disk MERPT1 parts.
- The non-activating tileset flag `skip_activate`.
- The spool candidate `rel-m5-pilot-01-spool-webmerc` left at status `built`.
- Gateway search measurements in `benchmarks/results/load_m9_geo0013.json` and `benchmarks/results/load_m9_geo0013_after.json`.
- Served coverage counted as `sum(sv)`, not `LEAST(st, sv)`.

Those facts are in [the current record](../current/README.md).
