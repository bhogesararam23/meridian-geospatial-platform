# GEO-0007 — M5: Global Gazetteer, Multilingual Search, Forward/Reverse Geocoding and Address Intelligence

**Status:** in_progress
**Branch:** `main` (direct-to-main policy)
**Start SHA:** `8af1e05` (verified = origin/main at task start, clean tree)

## Scope

Permitted source datasets → canonical geographic entities → searchable
gazetteer → multilingual indexing → candidate retrieval → ranking →
geocoding → versioned API → Meridian map interface. Plus M4 defect
closure (N1–N4) and three adversarial reviews.

Workstreams A–Q per task brief.

## Environment notes (verified at start)

- PostGIS 127.0.0.1:55432 (MERIDIAN_PG_* env), s3mock :59000.
- Tile server :8787, renderer demo :8090 (serving renderer/ root).
- Python 3.13; Node 24; no Rust toolchain.
- Audit findings: NO search/geocoding infra exists. Names are scalar
  assertions (`attr:<predicate>`). `geometry_versions.geom` is
  `geometry(Geometry,4326)` + GIST. `entities.public_id` =
  `mer:entity/<uuid>`. Adapters take whole-file bytes; extract stage
  resolves one archived blob. Acquire `url` override must be declared
  in the dataset card's `download_urls`.
- Dataset cards verified: geonames (accepted, CC-BY-4.0, dump dir URL
  only), overture-places (accepted_with_restrictions, per-source SPDX
  licences, s3 GeoParquet), usgs-gnis (accepted, CC0, direct shapefile
  zip URL), geoscape-g-naf (accepted_with_restrictions, CC-BY-4.0 +
  mail-generation carve-out + conditional commercial use, landing-page
  URL only — no direct file).
