# GEO-0007 Worklog

## 2026-12-03 — Start / Workstream A audit

- Verified `git fetch`: HEAD = origin/main = `8af1e05`, clean tree.
- Audit: no tsvector/trgm/geocode/gazetteer code anywhere; match engine
  "search" hits are blocking-cell expansion only. Names = scalar
  assertions via mapping attributes → `attr:<pred>` in release props.
  No multi-valued name representation in canonical model.
- `geometry_versions.geom geometry(Geometry,4326)` + GIST index —
  reverse geocoding substrate exists.
- Dataset cards re-read: geonames CC-BY-4.0 (dump directory URL, no
  per-file URLs yet); overture-places mixed per-source SPDX
  (CDLA/Apache/CC0, no OSM) via s3 GeoParquet; usgs-gnis CC0 direct
  shapefile zip; geoscape-g-naf CC-BY-4.0 + mail-generation carve-out +
  conditional commercial use, landing-page URL only (no direct file —
  likely disposition: blocked pending direct file/EULA scope).
- Adapter constraint discovered: `run_extraction` passes whole-file
  bytes; geonames needs streaming + optional second input
  (alternateNamesV2). Plan: adapter streams zip members line-wise;
  extract stage gains optional `extra_inputs` resolution for a second
  archived blob passed as a filesystem path kwarg.
- GeoNames pilot strategy: per-country zips (IN/JP/AE/RU/AU/US/…) for
  bounded multilingual coverage + streamed alternateNamesV2 filtered
  by collected geonameid set. allCountries' own `alternatenames`
  column preserved as source-provided variants.
