# ADR-0013 — Meridian-native routing graph engine (Postgres + in-process A*)

- **Status:** accepted
- **Date:** 2026-12-03
- **Decision owner:** Meridian architecture (GEO-0008)

## Context

M6 requires real road-network routing: versioned graph builds, directed
edges, restrictions, dynamic costing, navigation instructions, matrix /
nearest / map-match / isochrone services, self-hosted offline packages,
and licence-domain isolation (`open` vs `osm`).

Candidates evaluated against official docs:

- **Valhalla** (MIT): strongest feature match — dynamic request-time
  costing, multimodal, matrix/isochrone/match, offline graph tiles.
  Requires OSM PBF input (no TIGER/shapefile ingestion), a C++ build or
  multi-GB container images, and a tile-build pipeline
  (`valhalla_build_tiles`). Fits the `osm` licence domain naturally but
  cannot consume our `open`-domain TIGER graph without a lossy
  TIGER→OSM conversion that would itself need review.
- **OSRM** (BSD): CH precomputation per profile; car profile mature,
  foot/bike weak; profile/cost changes require reprocessing; also
  OSM-PBF-only input; C++ binary dependency.
- **GraphHopper** (Apache-2.0): flexible custom models, CH/Landmarks;
  JVM 17+ required (env has Java 8), graph import is OSM-oriented,
  per-profile graph artifacts; same PBF-input limitation.
- **Meridian-native**: graph tables in PostGIS + in-process A* over an
  adjacency loaded per generation. Full control of contracts, licence
  domains, dynamic costing, and provenance; reuses workflow engine,
  object store, and API patterns already proven in M3–M5.

## Environment evidence (measured 2026-12-03)

- Docker 29.8.0 (linux) available; no local C++ toolchain (no gcc/cmake);
  Java 8 only. External engines would run as containers — feasible but
  adds an unpinned image dependency and a separate graph format outside
  our checksum/release machinery.
- TIGER/Line 2025 roads (Delaware pilot): 13,182 LINESTRING records in
  New Castle County alone; attributes = LINEARID, FULLNAME, RTTYP,
  MTFCC only — no speeds, one-ways, access tags, or turn restrictions.
  No external engine can ingest this format natively.

## Decision

**Meridian-native routing graph** stored in Postgres, queried through a
versioned in-process engine (adjacency + A* / Dijkstra), exposed via
Meridian's own `/v1/routing` API. Valhalla remains the documented
scale-out path for OSM-domain planet routing (its tile format could be
produced as an additional graph artifact later).

Rationale:

1. **Licence-domain correctness**: our graph must keep `open` and `osm`
   domains separate with per-edge lineage. External engines assume a
   single OSM-derived input; forcing TIGER through an OSM conversion
   would blur provenance and still leave restrictions unrepresentable.
2. **Data fit**: the clean-domain pilot source (TIGER) is not ingestible
   by any candidate without custom conversion; the native path consumes
   our canonical extraction directly.
3. **Operational fit**: zero new runtime dependencies; graph artifacts
   are checksummed DB generations + optional packaged dumps through the
   existing object store; builds run on the existing durable workflow
   engine.
4. **Honest alpha scope**: regional graphs (≤ ~1M edges) are comfortably
   served by indexed adjacency + A*; CH/Landmark acceleration is a
   documented extension, not claimed now.

## Consequences

- We own graph schema, costing profiles, API contracts, and navigation
  generation — consistent with the platform ownership principle.
- Performance is bounded to regional graphs; planet scale requires the
  documented CH/partition extension or Valhalla adoption.
- Turn restrictions, one-ways, access tags, ferries, roundabouts are
  schema-supported but only populated where source data provides them
  (TIGER provides none — recorded as data gaps, not fabricated).
- Map matching and isochrones are implemented natively (bounded);
  quality is evaluated, not assumed.
