# Competitor and Open-Source Research

**Status:** Research synthesis (GEO-0001). All external claims cite primary sources; access date 2026-12-02 unless noted. "Documented" = stated by vendor/project; "inferred" = engineering judgment, labelled. Proprietary internals are not claimed.

This document underpins ADR-0004 through ADR-0010 and the architecture docs. Durable research memos with extended citations live in `docs/research/memos/` (TRACK-A through TRACK-E); key sources are listed per section.

## 1. Commercial mapping providers

| Provider | Data products | Geocoding/search | Routing/nav | Rendering | Offline | Self-host |
|---|---|---|---|---|---|---|
| **Google Maps Platform** | Roads, POIs, imagery, weather, elevation APIs | Geocoding + Places API (New) | Routes API, Navigation SDK, traffic-aware ETA | Proprietary vector internally; raster tile endpoints | Mobile SDK offline regions; limited | None — SaaS |
| **Apple Maps (MapKit)** | Own map data (not third-party licensed), Look Around, indoor | MKLocalSearch, Server API | MKDirections, turn-by-turn | Native OS vector renderer; MapKit JS | Best-in-class preinstalled offline | None |
| **HERE** | HD map, traffic, transit, truck attributes; OEM licensing heritage | Geocode & Search v7 | Routing v8, truck/EV, fleet | HERE SDK vector + raster tiles | Strong embedded/offline (automotive) | Limited enterprise (HD Map licensing) |
| **TomTom** | Orbis Maps (self-hostable vector dataset), traffic, truck | Search API v2 | Routing, Map Matching | Raster + vector tile APIs | SDK offline, narrower than HERE | Yes — Orbis Maps licensing |
| **Mapbox** | Streets tileset (OSM-lineage + enrichment), imagery | Geocoding v6, Search Box | Directions, Matrix, Isochrone, Navigation SDK | **MVT — most open commercial stack**; Mapbox GL JS open-sourced | Mobile SDK offline packs | Renderer yes (open); tiles no (enterprise download only) |
| **Bing Maps → Azure Maps** | Consolidated into Azure Maps; **Bing Maps Enterprise retired — sales ended 2024-06-30, service ends 2028-06-30** | Azure Maps Search | Route/Matrix/Range/truck | Raster-centric; limited vector | — | None |
| **Esri ArcGIS** | Living Atlas, partnerships (HERE-derived layers historically) | World Geocoding Service, downloadable locators | Route service, Network Analyst, Navigation SDK | MVT vector tiles + JS SDK (closed) | Runtime offline packages | **Strongest — ArcGIS Enterprise full self-host** |

Key takeaways:

- **No provider offers self-hostable map *data* except Esri (full stack, expensive) and TomTom (Orbis licensing).** Meridian's self-hosting story is genuinely differentiated.
- **Bing Maps' dated retirement** demonstrates consolidation/platform risk for closed providers — validates provider-agnostic architecture.
- Mapbox's open-sourcing of GL JS produced the MapLibre ecosystem — evidence that open renderer + proprietary tiles is a viable open-core pattern Meridian can invert (open data + own renderer).
- Coverage/freshness/ranking internals are proprietary everywhere; quality claims must be benchmarked, not assumed.

Sources: developers.google.com/maps docs; developer.apple.com/mapkit; here.com platform docs; developer.tomtom.com (Orbis); docs.mapbox.com + github.com/mapbox/mapbox-gl-js; blogs.bing.com/maps retirement announcement + learn.microsoft.com/azure/azure-maps; developers.arcgis.com + esri.com pricing.

## 2. Open geographic ecosystems

| Source | Contributes | Coverage/update | Licence | Meridian relevance |
|---|---|---|---|---|
| **OpenStreetMap** | Only global community vector basemap: roads, buildings, landuse, POIs, sparse addresses, boundaries, waterways | Continuous edits; planet file + daily diffs; event-driven freshness | **ODbL 1.0** | Irreplaceable road/building/landuse source — but share-alike constraints require the isolated-domain architecture (ADR-0008) |
| **Overture Maps Foundation** | GeoParquet themes: transportation, buildings, places, addresses, divisions, base, GERS IDs | Monthly releases, versioned schema | Per-source SPDX `license` field; Places theme documented as OSM-free — **other themes require per-theme licence audit before bootstrap reliance** | **Most important bootstrap source** — permissive, global, structured, provenance-per-record is the industry template |
| **Protomaps** | Open-source basemap tile pipeline (Planetiler profile) → daily planet PMTiles | Daily planet builds | Software BSD-3; data inherits upstream (ODbL for OSM parts) | Reference implementation for Meridian's tile pipeline; proves self-hosted global basemap feasibility |
| **Natural Earth** | Curated small-scale global layers (1:10m–1:110m): boundaries, places, rivers, coastline | Periodic manual releases | **Public domain** | Zero-friction low-zoom/context layer |
| **GeoNames** | ~12M+ place names, coordinates, admin codes, alternates, postal codes | Daily dumps | **CC BY 4.0** | Primary global toponymy for geocoding/labels; points only, no polygons |
| **NGA GNS** | Authoritative foreign geographic names (US intel community) | Periodic BGN/PCGN updates | US federal public domain (verify per doc) | Authoritative international toponymy complement to GeoNames |
| **USGS GNIS** | US domestic authoritative names | Periodic releases | US public domain | US names; pairs with Census TIGER |
| **DataMeet** | India boundary/community datasets (incl. disputed-territory composites) | Community/ad hoc | Repo CC BY 4.0; per-dataset varies (OSM-derived carry ODbL) | Model for community-data program; India disputed-boundary handling |
| **HDX (OCHA)** | Humanitarian boundaries (COD-AB), health facilities, camps | Per-crisis uploads | Per-dataset; CC BY 3.0 IGO common | Crisis-region POIs commercial providers lack; partnership model |
| **ArcGIS Hub** | Largest aggregator of government open feature services | Publisher-dependent | Per-item mixed — audit mandatory | Discovery channel for government POIs/boundaries |
| **Zenodo** | Research datasets (regional DEMs, surveys, historical maps) | Deposit-based | Per-deposit, licence required | Long-tail research/specialized layers |
| **National portals** (data.gov, data.gov.uk, EU INSPIRE, PDOK, IGN, BKG, OS, Geoscape, IBGE, etc.) | Authoritative national foundational data | Varies | Varies — US public domain; EU PSI/CC-BY-family; some custom (quarantine) | Long-tail authoritative coverage; registry seeds in DATA_AND_LICENSING_POLICY.md §8 |

Cross-cutting findings:

1. **Two viable data foundations:** permissive bootstrap (Overture + Natural Earth + GeoNames + government open data) with OSM as secondary/validation layer — the industry-proven pattern avoiding ODbL contamination of the commercial core.
2. **Geocoding/search is the weakest open link** — names exist (GeoNames/GNS/GNIS) but POI/address geocoding must be built from Overture places + licensed sources; Pelias/Nominatim patterns apply (see §4d).
3. **Licensing hygiene is the dominant engineering constraint** — per-record `sources`/`license` (Overture's model) is the template for Meridian's provenance.

Sources: openstreetmap.org/copyright + osmfoundation.org legal FAQ + opendatacommons.org ODbL-1.0; docs.overturemaps.org (attribution, schema, release notes); docs.protomaps.com; naturalearthdata.com/about/terms-of-use; geonames.org/export; geonames.nga.mil; usgs.gov GNIS; github.com/datameet/maps; data.humdata.org; hub.arcgis.com; zenodo.org.

## 3. Open-source engineering systems — adopt / adapt / avoid

### 3a. Vector tile generation

- **Planetiler** (Java, Apache-2.0): builds a global vector tileset on one machine in ~3h/16 cores with no database. Architecture: profile-driven feature mapping → two-pass OSM read (node cache + relation membership, disk spill) → external sort by tile ID → parallel MVT encode → MBTiles/PMTiles. The memory bottleneck (node locations, relation membership) is solved by spill + two passes. **ADOPT the architecture** — possibly ship first as a Planetiler profile, then evaluate native rewrite.
- **PMTiles** (spec v3): single-file archive, HTTP Range Requests, ~70% dedup savings, read-only, CDN-zero-maintenance. **ADOPT as primary static distribution**; dynamic serving needed for mutable layers (PMTiles can't update in place).
- **tippecanoe** (C++, Felt-maintained): streams arbitrary GeoJSON, aggressive low-zoom generalization/coalescing. **ADAPT** its density-management logic; wrong fit as primary generator (fidelity-first vs scale-independent trade-off).
- **Avoid:** PostGIS-only tile generation for global basemaps; per-tile-file storage at planet scale.

### 3b. Client rendering

- **MapLibre GL JS** (BSD-3-Clause, WebGL2, v6): declarative Style Spec is the central contract shared (spec-only, not code) with **MapLibre Native** (C++ core, Metal/Vulkan/WebGPU backends). Worker-based tile parse/layout; GPU-interpolated styling. **ADOPT** as web renderer; treat Style Spec as versioned contract with conformance tests (GL JS and Native drift is a documented risk).
- **Leaflet** (BSD-2, ~40KB): DOM/SVG raster-first, no WebGL. **ADAPT** only as lightweight raster embed — wrong as primary vector renderer.

### 3c. Routing

The field splits on one axis: **preprocessed fixed-cost graphs** (OSRM contraction hierarchies — sub-ms queries but profiles baked at build time, reprocessing for any cost change) vs **dynamic request-time costing over tiled hierarchical graphs** (Valhalla — `mjolnir` builds levelled graph tiles with rich edge attributes; `Sif` costing evaluates per-request vehicle/time/traffic; `Thor` paths over tiles; regional tile updates like vector map data).

- **Valhalla's model is most aligned** with an independent multi-modal platform (car/truck/bike/pedestrian/transit + traffic from one graph). **ADOPT the model**; engine selection (Valhalla itself vs own implementation informed by it) deferred to M6.
- **OSRM CH** as query accelerator for fixed high-volume profiles — **ADAPT** later if needed.
- **GraphHopper** (Java, encoded values + pluggable custom models): middle ground; CH mode shares OSRM's fixed-weighting constraint. **ADAPT** its cost-model expression design.
- **Avoid:** baking all costing into the graph at build time as the only mechanism.

### 3d. Geocoding / search

- **Nominatim** (Postgres-native, PHP frontend, GPLv2): gazetteer pipeline — osm2pgsql flex → `place` → rank-ordered indexing → `placex` search table with address-part computation and importance scoring. **ADAPT the model** (rank hierarchy, address computation), not the stack.
- **Pelias** (Node.js, MIT, Elasticsearch): importer architecture normalizing heterogeneous licensed datasets (OSM, OpenAddresses, WoF, GeoNames, CSV) into one ES document model + libpostal query parsing. **ADOPT the importer pattern** — maps directly onto Meridian's per-dataset provenance/licensing; each importer carries rights metadata.
- Search engine: Postgres (pg_trgm/tsvector) may suffice initially preserving the OSGeo stack; Elasticsearch/OpenSearch justified if multilingual fuzzy search at global scale demands it — **deferred to M5 with benchmark**.
- **Avoid:** conflating licence domains in one index without attribute-level provenance.

### 3e. Geometry / CRS / formats — the OSGeo C stack

The cleanest composable architecture in geospatial computing:

| Library | Responsibility | Licence |
|---|---|---|
| **GDAL/OGR** | 200+ raster/vector formats, reprojection hooks, tiling | MIT/X |
| **PROJ** | CRS/transformations, ISO-19111 model, `proj.db` (EPSG+IGNF+ESRI), grid shifts, late-binding ops | MIT |
| **GEOS** | 2D computational geometry (JTS port): predicates, ops, WKB/WKT, STR index | LGPL (C API for ABI/licence safety) |

PostGIS binds all three into SQL. **ADOPT as-is** — most battle-tested components in geospatial computing, permissive licences. **Avoid:** hand-rolled reprojection or geometry predicates anywhere (datum-shift edge cases are what PROJ exists to solve).

Sources: Planetiler ARCHITECTURE.md/PLANET.md + OSM Wiki; PMTiles spec v3 + protomaps docs; tippecanoe repo + Felt announcement; MapLibre GL JS/Native ARCHITECTURE.md + maplibre.org docs; valhalla.github.io (introduction, dynamic costing) + mjolnir pipeline docs; OSRM/GraphHopper technical docs; Nominatim develop docs; pelias.io + pelias/schema; gdal.org, proj.org, OSGeo project pages.

## 4. Synthesis for Meridian

| Engine need | Recommended pattern | Binding decision |
|---|---|---|
| Basemap/data bootstrap | Overture + government open data + Natural Earth/GeoNames; OSM isolated (ADR-0008) | ADR-0008 |
| Tile generation | Planetiler-style sort-and-stream; native or profile-first at M4 | ADR-0010 |
| Tile distribution | MVT + PMTiles static; dynamic for mutable layers | ADR-0010 |
| Rendering | MapLibre GL JS + Native via shared Style Spec | M4 |
| Routing | Valhalla-model tiled graph + dynamic costing | M6 |
| Geocoding/search | Pelias-pattern importers + Nominatim-model gazetteer; engine TBD | M5 |
| Geometry/CRS | GDAL + PROJ + GEOS via PostGIS; canonical lon/lat-first | ADR-0004 |
| Canonical store | Postgres+PostGIS + object-store archive + Parquet analytics | ADR-0006 |
| Partitioning | H3 vs S2 — prototype before M2 | ADR-0005 |
| Operations | Proposal pipeline + durable workflows + self-hosted models | ADR-0007/0009 |

**Deliberate non-decisions preserved:** routing engine implementation, search engine, renderer implementation, model selection, orchestration runtime — all deferred to their milestones with evaluation criteria recorded in ADRs.
