# Known limitations index

**Purpose:** Durable map from prose limitations / NOT-RUN items to GitHub issues.  
**Parent process issue:** [#43](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/43)  
**Milestones:** [M9 — Global expansion](https://github.com/bhogesararam23/meridian-geospatial-platform/milestone/1), [M10 — Hardening and productization](https://github.com/bhogesararam23/meridian-geospatial-platform/milestone/2)  
**Label:** `known-limitation`

This document **tracks** limitations. It does **not** claim any of them are fixed. Close the linked issue when the limitation is resolved or explicitly waived.

Sources inventoried: `PROJECT_STATUS.md`, `docs/current/ROADMAP.md`, `docs/product/PRODUCT_LIMITATIONS.md`, `docs/engineering/WORKSTREAM_STATUS.md`, `docs/engineering/research/C03_DISCOVERY_LOG.md`, `tasks/active/*/HANDOFF.md` / `WORKLOG.md`, and issue #43 checklist + re-audit notes.

## Newly filed under #43 (this pass)

| Issue | Limitation | Milestone |
| --- | --- | --- |
| [#108](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/108) | ADR-0005 physical partitioning still deferred for canonical storage | M9 |
| [#109](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/109) | Coverage still ~1.98% of staged promotable features / 7 regions only | M9 |
| [#110](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/110) | Routing uses estimated speeds only | M9 |
| [#111](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/111) | Pilot routing graph has zero turn restrictions | M9 |
| [#112](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/112) | Search has no street-address coverage | M9 |
| [#113](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/113) | Assertion-level licence domains not projected into search name rows | M9 |
| [#114](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/114) | G-NaF and Overture place ingest remain deferred | M9 |
| [#115](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/115) | Renderer line-label placement incomplete | M9 |
| [#116](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/116) | Raster pilot archive covers z8 only | M9 |
| [#117](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/117) | Dynamic MVT endpoint lacks property-filter parity | M9 |
| [#118](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/118) | Polar seam clips rather than duplicates | M9 |
| [#119](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/119) | Pilot vector archive admin-0 / sparse class coverage | M9 |
| [#120](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/120) | Coarse tile zooms (&lt;3) still stream every spatial bin | M9 |
| [#121](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/121) | Serial `build_tileset` path still parses the whole release DOM | M9 |
| [#122](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/122) | Zooms below the spatial index remain single-owner partitions | M9 |
| [#123](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/123) | PITR / WAL archiving and recovery drill not completed | M10 |
| [#124](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/124) | Single-node dev database — no HA / multi-node topology | M10 |
| [#126](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/126) | TLS handshake evidence still missing (ops drill) | M10 |
| [#127](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/127) | Soft-mode municipal ADA rights review not done | M10 |
| [#128](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/128) | Time-dependent routing blocked pending admitted GTFS | M10 |
| [#129](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/129) | Pedestrian / cycling routing gate not production-cleared | M10 |
| [#131](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/131) | Renderer residency / memory measurements not captured | M10 |
| [#132](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/132) | Search QueryCache hit-rate not measured on live gateway | M10 |

## Already tracked (do not duplicate)

| Issue | Limitation / NOT-RUN theme | Notes |
| --- | --- | --- |
| [#23](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/23) | Docker deploy stack / S3 tests / browser E2E never exercised in CI | Also under epic [#21](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/21) |
| [#20](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/20) | TLS profile / nginx hardening | Handshake drill evidence filed separately as #126 |
| [#25](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/25) | Dependency scanning (`pip-audit` / `npm audit`) absent | Covered by #25 acceptance criteria |
| [#42](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/42) | No root LICENSE | Owner decision |
| [#44](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/44) | Antimeridian-crossing geometries stored uncut | Sub-issue of #43 |
| [#45](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/45) | Oversized geometries → centroid (historical) | **Closed** — ADR-0016 removed centroid fallback |
| [#46](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/46) | Unknown-direction edges treated two-way | **Closed** — assumption exposed; OSM/direction source remains #47 |
| [#47](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/47) | OSM / second lawful road source decision | Blocks valid direction-aware routing |
| [#51](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/51) | Independent review still required | AGENTS.md §6 |
| [#52](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/52) | Circular search/matching evaluation sets | Independent goldens needed |
| [#55](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/55) | Tile rejection/clip counts not aggregated into manifest | Related spatial residual |
| [#59](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/59) | `/metrics` per-process / multi-worker scrape semantics | **Closed** as implemented with documented caveat |
| [#62](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/62) | Journey verified only against mock gateway; no live-stack MVP run | |
| [#63](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/63) | Rust/Go kernels opt-in duplicates without promote/sunset criteria | |

## Explicit won't-track (or fixed, no new issue)

| Item | Reason |
| --- | --- |
| Routing “alternatives stub” | Implemented (`meridian/routing/alternatives.py`); no longer a limitation |
| Spatial tile partitioning / centroid fallback | Tracked and closed via #45 + ADR-0016 |
| Gateway `/metrics` existence | Delivered; residual scrape semantics were #59 |
| `pip-audit` as a standalone issue | Already acceptance criterion on #25 |

## Checklist map for #43

| #43 checklist / re-audit item | Tracking |
| --- | --- |
| Docker / S3 / browser E2E NOT RUN | #23 |
| ADR-0005 physical partitioning deferred | #108 |
| Coverage 1.98% / 7 regions | #109 |
| Metrics | #59 (closed) |
| TLS | #20 (+ handshake evidence #126) |
| PITR / WAL | #123 |
| Single-node dev DB | #124 |
| Routing estimated speeds | #110 |
| Zero turn restrictions | #111 |
| No OSM road data | #47 |
| Search street-address | #112 |
| Assertion-level licence projection | #113 |
| G-NaF / Overture deferred | #114 |
| Renderer line-label placement | #115 |
| Raster z8-only archive | #116 |
| Dynamic MVT property-filter parity | #117 |
| Polar seam clips | #118 |
| Admin-0 / sparse pilot archive coverage | #119 |
| Coarse zooms stream every bin | #120 |
| `build_tileset` whole-release parse | #121 |
| Zooms below index single-owner | #122 |
| Soft-mode municipal ADA rights review | #127 |
| Time-dependent routing / GTFS | #128 |
| Pedestrian / cycling gate | #129 |
| Renderer residency measurements | #131 |
| QueryCache hit-rate measurement | #132 |

## Maintenance

When a new limitation appears only in prose (`NOT RUN`, “Not production-ready”, HANDOFF risks):

1. Search this index and open issues for duplicates.
2. File a `known-limitation` issue (or record an explicit won't-track reason here).
3. Add a row to the tables above in the same PR that documents the limitation.
4. Prefer linking here from status docs instead of restating long limitation lists.
