# Research Memo (raw) — Mapping Providers & Open Geographic Ecosystems

**Source:** independent research subagent, 2026-12-02. Read-only research; claims labelled documented/inferred. Cleaned from subagent output (a duplicated draft section was merged; content preserved). This file is the durable citation record for `../COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md` §1–2.

---

## PART 1 — Commercial Mapping Providers

### Google Maps Platform
Data products: Maps SDKs, Places API (New), Geocoding, Directions/Distance Matrix/Routes API, Street View, Solar/Wind/Weather APIs. Geocoding/search: forward/reverse + Places text/nearby search. Routing: Routes API driving/walking/cycling/transit, traffic-aware ETA, fleet optimization, turn-by-turn nav SDKs. Rendering: proprietary vector internally; raster tile endpoints. Offline: mobile SDK offline regions. Pricing: per-SKU API pricing. Self-hosting: none. Sources: https://developers.google.com/maps/documentation/routes/overview · https://developers.google.com/maps/documentation/places/web-service/overview · https://developers.google.com/maps/billing-and-pricing

### Apple Maps (MapKit)
Data: own map data (not third-party licensed), Look Around, indoor maps. Geocoding/search: MKLocalSearch, CLGeocoder, Server API. Routing: MKDirections, turn-by-turn, CarPlay. Rendering: native OS vector renderer; MapKit JS. Offline: preinstalled on devices — best-in-class among cloud providers. Pricing: free within developer tier, then usage. Self-hosting: none. Sources: https://developer.apple.com/documentation/mapkit · https://developer.apple.com/maps/

### HERE
Data: HD map, traffic, transit, truck attributes; OEM/automotive heritage (HD Live Map licensing). Geocoding/search: Geocode & Search v7. Routing: Routing v8 truck/EV/fleet/time-dependent. Rendering: HERE SDK vector + raster tiles. Offline: strong embedded/automotive offline regions. Pricing: freemium SaaS; enterprise contracts. Self-hosting: limited enterprise HD map licensing. Sources: https://www.here.com/docs/bundle/geocoding-and-search-api-v7-api-reference-v7/en-us/docs/swagger/ · https://www.here.com/docs/bundle/navigation-sdk-developer-guide-v3-api-reference-v3-latest/en-us/docs/here_navigation_sdk.html

### TomTom
Data: Orbis Maps (self-hostable vector dataset), traffic Flow/Incidents, truck, SDII sensor ingestion. Search API v2, Routing API, Map Matching API. Rendering: raster tiles + vector tiles API (MapLibre-compatible). Offline: SDK offline, narrower than HERE. Pricing: freemium/transaction. Self-hosting: yes via Orbis Maps licensing. Sources: https://docs.tomtom.com/ · https://developer.tomtom.com/orbis-maps-api/documentation/product-information/api-reference/about-the-orbis-maps-api

### Mapbox
Data: Streets vector tile schema (openly documented), imagery, terrain. Geocoding v6, Search Box. Directions/Matrix/Isochrone/Map Matching/Navigation SDKs. Rendering: MVT vector tiles; Mapbox GL JS open-sourced (BSD-ish) → MapLibre fork. Offline: mobile SDK packs. Pricing: usage/SKU. Self-hosting: renderer yes; tiles enterprise-only. Sources: https://docs.mapbox.com/api/ · https://docs.mapbox.com/data/tilesets/reference/mapbox-streets-v8/ · https://github.com/mapbox/mapbox-gl-js · https://www.mapbox.com/pricing

### Bing Maps → Azure Maps
Bing Maps for Enterprise sales ended 2024-06-30; service support ends 2028-06-30 (documented retirement). Azure Maps: Search, Route/Matrix/Range/truck, Render, Weather, Timezone. Rendering raster-centric, limited vector. No self-hosted map data path. Sources: https://blogs.bing.com/maps/2024/5/Microsoft-Announces-Vision-for-Next-Generation-of-Enterprise-Maps/ · https://learn.microsoft.com/en-us/azure/azure-maps/migrate-bing-maps-overview · https://azure.microsoft.com/en-us/pricing/details/azure-maps/

### Esri ArcGIS
Data: Living Atlas, World Imagery/Topo, partnership layers; geocoding locators downloadable/self-hostable. Routing: Route service, Network Analyst, Navigation SDK. Rendering: MVT vector tiles + ArcGIS JS SDK (closed, token auth). Offline: Runtime packages, offline locators. Pricing: credits/enterprise quote. Self-hosting: strongest — ArcGIS Enterprise full-stack on customer infra. Sources: https://developers.arcgis.com/rest/geocode/api-reference/overview-world-geocoding-service.htm · https://www.esri.com/en-us/arcgis/products/arcgis-platform/pricing

## PART 2 — Open Geographic Ecosystems

### OpenStreetMap
Only global community-maintained openly-licensed vector basemap (roads, buildings, landuse, POIs, sparse addresses, admin boundaries, waterways). Continuous edits; planet file + daily diffs; Geofabrik/BBBike regional extracts. ODbL 1.0 (post-2012-09-12 contributions; earlier CC BY-SA 2.0). Coverage quality varies steeply by region. Limitations: tag-based model, no enforced schema, no SLA. Sources: https://www.openstreetmap.org/about · https://www.openstreetmap.org/copyright · https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ · https://opendatacommons.org/licenses/odbl/1-0/ · https://operations.osmfoundation.org/policies/tiles/

### Overture Maps Foundation
GeoParquet themes on AWS/Azure: transportation, buildings, places, addresses, divisions, base, GERS. Sources: Meta, Microsoft, Foursquare (Apache-2.0), TomTom (CDLA-Permissive), AllThePlaces (CC0), government sources (US Census TIGER etc.). Places theme CDLA-Permissive-2.0/Apache-2.0 and explicitly contains no OSM data; other themes may include OSM-derived components under ODbL where applicable — per-record `license`/`sources` properties track provenance (per-theme audit required before reliance). Monthly releases, versioned schema. Limitations: young project, evolving schema, coverage gaps, POI data US/Europe-centric, raw data only. Sources: https://docs.overturemaps.org/ · https://docs.overturemaps.org/attribution/ · https://docs.overturemaps.org/guides/places/ · https://docs.overturemaps.org/blog/2025/09/24/release-notes/ · https://overturemaps.org/open-data-sources-partners/

### Protomaps
Open-source basemap tile pipeline: Planetiler profile → daily planet PMTiles; free daily builds + custom build APIs. Software BSD-3; data inherits upstream licences. Sources: https://docs.protomaps.com/ · https://github.com/protomaps

### Natural Earth
Curated small-scale (1:10m/1:50m/1:110m) global vector+raster: admin boundaries, populated places, rivers/lakes, coastline. Public domain (authors' waiver). Periodic manual releases. Sources: https://www.naturalearthdata.com/ · https://www.naturalearthdata.com/about/terms-of-use/

### GeoNames
~12M+ place names with coordinates, admin codes, alternate names, postal codes; daily dumps + web services. CC BY 4.0. "As is"; crowd-aggregated; points only. Sources: https://www.geonames.org/export/ · https://www.geonames.org/datasources/

### NGA Geographic Names Server (GNS)
US NGA authoritative foreign geographic names; romanized + native scripts; coordinates + feature types. US federal public domain (verify per document). Periodic BGN/PCGN updates. Points only. Sources: https://geonames.nga.mil/

### USGS GNIS
US domestic authoritative names (populated places, streams, summits). USGS public domain. Periodic releases. Sources: https://www.usgs.gov/us-board-on-geographic-names

### DataMeet
Indian open geodata community; `datameet/maps` repo incl. composite disputed-territory boundaries. Repo CC BY 4.0; per-dataset varies (OSM-derived carry ODbL). Sources: https://github.com/datameet/maps/ · https://github.com/datameet/maps/blob/master/Country/README.md

### Humanitarian Data Exchange (HDX)
UN OCHA platform: COD-AB admin boundaries, health facilities, refugee/camp data, 3W. Per-dataset licences (CC BY variants common); CC BY 3.0 IGO on COD-AB. Crisis-region concentration. Sources: https://data.humdata.org/ · https://data.humdata.org/faqs/terms

### ArcGIS Hub
Esri open-data sharing: thousands of government/NGO feature services (ArcGIS REST/GeoJSON). Per-item licences — mixed, audit mandatory. Sources: https://hub.arcgis.com/

### Zenodo
CERN research repository; licence required per deposit (CC variants, custom, restricted); DOIs + OAI-PMH. Long-tail research data. Sources: https://zenodo.org/

### Public GIS repositories / national portals
OpenTopography, PANGAEA, national portals (data.gov, data.gov.uk, EU INSPIRE), USGS National Map (public domain), INSPIRE-mandated EU harmonized data. Licence varies by country — audit mandatory. Sources: https://www.usgs.gov/ · https://inspire.ec.europa.eu/

## Cross-cutting observations

1. Two viable data foundations: permissive bootstrap (Overture *non-ODbL themes only* + government open data + gazetteers) with OSM as secondary/validation layer — avoids share-alike contamination of the core (subject to per-theme licence audit; Overture themes are mixed ODbL/CDLA — see TRACK-E correction 2026-12-02).
2. No commercial provider offers self-hostable map data except Esri (full stack) and TomTom (Orbis).
3. Vector tiles + open tile schema (MVT/PMTiles) is the industry standard.
4. Bing Maps retirement (2028) signals consolidation risk.
5. Geocoding/search is the weakest open link.
6. Licensing hygiene is the dominant engineering constraint; Overture's per-record provenance is the template.
