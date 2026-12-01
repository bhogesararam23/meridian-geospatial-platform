# Research Memo (raw) — Open-Source Geospatial Systems

**Source:** independent research subagent, 2026-12-02. Primary sources cited; [verified] = confirmed against cited docs, [inference] = engineering judgment. Durable citation record for `../COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md` §3.

## 1. Rendering & clients

- **MapLibre GL JS** (BSD-3-Clause; corrected 2026-12-02 audit — was mislabelled BSD-2): forked from Mapbox GL JS 1.13 when Mapbox v2 went proprietary; v6 requires WebGL2, ESM-only. Style Specification is the central contract shared (spec-only) with MapLibre Native; worker-based tile parse/layout, GPU bucket rendering. Limitations: WebGL2-only, ~300KB gzipped. Sources: https://github.com/maplibre/maplibre-gl-js/blob/main/ARCHITECTURE.md · https://maplibre.org/projects/gl-js/
- **MapLibre Native** (BSD-2): C++ core + platform SDKs; pluggable backends (OpenGL ES 3.0, Metal, Vulkan, WebGPU). GL JS and Native share only the spec — spec drift is a documented risk. Sources: https://github.com/maplibre/maplibre-native/blob/main/ARCHITECTURE.md · https://maplibre.org/maplibre-native/docs/book/platforms/index.html
- **Leaflet** (BSD-2, ~40KB): DOM/SVG raster-first, no WebGL; poor past a few thousand vector features. Right for lightweight embeds, wrong as primary vector renderer. Source: https://makewithmaplibre.com/from-leaflet/

## 2. Vector tile generation

- **Planetiler** (Java, Apache-2.0/MIT per repo): global vector tileset on one machine, no DB. 3 phases: profile-driven SourceFeature mapping → two-pass OSM read (node lat/lon + relation membership cached in LongLongMap/LongLongMultimap or disk) → external sort by tile ID → parallel MVT encode → MBTiles/PMTiles. Planet: ~65GB PBF → ~99GB tileset in ~3h/16 cores; ~1.5× input RAM, 5–10× disk. Profiles are plugins; Protomaps basemaps = Planetiler profile emitting planet.pmtiles. Sources: https://github.com/onthegomap/planetiler/blob/main/ARCHITECTURE.md · https://github.com/onthegomap/planetiler/blob/main/PLANET.md · https://wiki.openstreetmap.org/wiki/Planetiler
- **PMTiles v3**: single-file archive (127-byte header + root dir + JSON metadata + leaf dirs + tile data), HTTP Range Requests, per-tile/directory compression (gzip/brotli/zstd), read-only, internal dedup. Decouples generation from serving; S3/CDN zero-maintenance. Sources: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md · https://docs.protomaps.com/pmtiles/
- **tippecanoe** (C++; original Mapbox, now Felt-maintained): streams GeoJSON/FlatGeobuf/CSV; per-tile dropping/simplification/coalescing for scale-independent overviews. Sources: https://github.com/mapbox/tippecanoe · https://github.com/felt/tippecanoe · https://felt.com/blog/erica-fischer-tippecanoe-at-felt

## 3. Routing engines

- **OSRM** (C++, MIT): contraction hierarchies — nodes contracted with shortcut edges at preprocessing; sub-ms queries; profiles baked at build time (Lua); profile change = full reprocess. Sources: https://github.com/Project-OSRM/osrm-backend · https://sumguy.com/osrm-vs-valhalla-vs-graphhopper/
- **Valhalla** (C++, MIT; Mapzen/Tiger lineage): `mjolnir` pipeline (PBFGraphParser Lua transforms → GraphBuilder → GraphEnhancer/HierarchyBuilder/TransitBuilder) → binary graph tiles in levels (highway→arterial→local→transit) with shortcuts; dynamic costing via Sif at query time (vehicle/dimensions/time-dependent restrictions); Thor pathfinding. Regional tile updates like vector map data. Sources: https://valhalla.github.io/valhalla/start/introduction/ · https://valhalla.github.io/valhalla/concepts/costing/dynamic-costing/
- **GraphHopper** (Java, Apache-2.0): GraphHopperStorage node/edge rows + encoded values (speed/access/class) + weighting formula; CH "speed mode" vs flexible custom models (JSON). Germany import ~10min; CH needs more RAM. Sources: https://github.com/graphhopper/graphhopper/blob/master/docs/core/technical.md · https://github.com/graphhopper/graphhopper/blob/master/docs/core/custom-models.md

## 4. Geocoding & search

- **Nominatim** (PHP frontend, C toolchain, GPLv2): osm2pgsql flex → place → rank-ordered indexing triggers → placex (rank_search/rank_address, importance, parent IDs, geometry_sector spatial hash, country partition); address computation in PL/pgSQL; importance from Wikipedia pageviews. Planet import days; Postgres-native scaling only. Sources: https://github.com/osm-search/Nominatim/blob/master/docs/develop/overview.md · https://nominatim.org/release-docs/latest/develop/Database-Layout/
- **Pelias** (Node.js, MIT, Elasticsearch): pluggable importers normalize heterogeneous sources (OSM, OpenAddresses 300M+, Who's on First, GeoNames, Polylines, CSV) into one ES doc model; libpostal parses queries; fallback queries drop granular components. Sources: https://pelias.io/ · https://github.com/pelias/schema · https://pelias.io/milestones/libpostal_integration/proposal.html

## 5. Geometry/CRS/format libraries (OSGeo C stack)

- **GDAL/OGR** (MIT/X): 200+ raster/vector formats, reprojection hooks, warping/tiling; depends on PROJ ≥6.3, GEOS optional. Sources: https://gdal.org/en/stable/about.html · https://www.osgeo.org/projects/gdal/
- **PROJ** (MIT): ISO-19111 model, proj.db (EPSG+IGNF+ESRI registries), WKT/WKT2/PROJJSON, grid-based datum shifts (NTv2/GTX), late-binding ops by area-of-use/accuracy. Sources: https://proj.org/en/latest/resource_files.html · https://github.com/OSGeo/PROJ
- **GEOS** (LGPL): 2D computational geometry, JTS port — predicates/operations/WKB/WKT/STR index/prepared geometries; C API for ABI/licence stability. Sources: https://libgeos.org/ · https://osgeo.github.io/OSGeoLive-doc/en/overview/geos_overview.html

## 6. Recommendations recorded

- Tiles: ADOPT Planetiler architecture; ADAPT PMTiles + tippecanoe generalization logic; AVOID PostGIS-only global tilegen and per-tile files.
- Rendering: ADOPT MapLibre GL JS + Native via versioned Style Spec; Leaflet embed-only.
- Routing: ADOPT Valhalla tiled-graph + dynamic-costing model; OSRM CH as later accelerator; ADAPT GraphHopper cost-model expression.
- Geocoding: ADOPT Pelias importer pattern; ADAPT Nominatim gazetteer model; search engine deferred to M5 benchmark.
- Geometry: ADOPT GDAL+PROJ+GEOS; AVOID hand-rolled reprojection/predicates.
