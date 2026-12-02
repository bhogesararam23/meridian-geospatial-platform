# GEO-0005 Pilot — natural-earth-10m-cultural (real source run)

Date: 2026-12-02. Environment: local PostGIS (127.0.0.1:55432), real HTTPS
download from `https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip`
(4,930,492 bytes, application/zip).

## Source selection

Registry card `natural-earth-10m-cultural`: `admission_status=accepted`,
`licence_domain=open` (CC0-1.0, verified), direct download URL, EPSG:4326
lon/lat coverage. Chosen over `os-opendata-boundary-line` (its registry URL
is a landing page, not a file — would need a documented manual-fetch path)
and `usgs-gnis`/`geoboundaries` (multi-hundred-MB zips / repo URLs — poor
fit for a controlled first pilot). No OSM-derived data used (ADR-0008).

## Execution

Workflow `b314cbfb-e33d-49af-8fcc-3aa5a627a6ef`, kind `ingest_dataset`,
idempotency key `pilot-ne-admin0-0001`, input
`pilot/ne-admin0-input.json` (adapter `shapefile`, `id_column=ne_id`,
entity_class `country`, mapping_version `1.0`).

First `workflow run` attempt: acquire stage died after 3 attempts —
`TypeError: 'NoneType' object is not callable` in
`acquire/urlsafety.validate_url`. Root cause: `acquire.engine.acquire`
defaults `resolver=None` and `downloader.download` forwarded it verbatim;
`validate_url`'s `resolver` default only applies when the argument is
omitted, so `None` was called as a function. All existing tests inject a
resolver explicitly, so the real network path was never exercised.
Fixed in `meridian/acquire/downloader.py` (`resolver=None` →
`resolve_host_ips`) + regression test
`DownloaderTest.test_default_resolver_when_none`. Stage retried via
`workflow retry <stage_id>` and the full 8-stage pipeline then completed.

## Results (actual DB state)

- acquire: real 4.9 MB zip archived content-addressed; manifest + profile
  recorded.
- extract (adapter `shapefile` 1.0): **258 source_records**, all with
  stable `ne_id` native IDs, EPSG:4326 geometry from `.prj` WKT.
- map/quality: mapping dry-run clean; **1550 quality_assessments**
  persisted across 6 rules.
- match: **0 candidate_matches** — correct for a first ingest with an
  empty canonical store (nothing to match against).
- propose/verify/decide: 258 `entity_create` proposals, deterministic
  verdicts recorded, policy decisions applied.
- **257 entities created** (entity_class `country`), each with a
  `geometry_versions` row (257 total) — real admin-0 polygons.
- **1 proposal rejected by policy**: Egypt — `geometry_validity: Ring
  Self-intersection[35.6210871060001 23.1392929140001]`. This is genuine
  source-data error in Natural Earth 10m admin-0 caught deterministically;
  the record remains in `source_records`/`quality_assessments` for audit.
  Exactly the fail-closed behaviour the milestone requires — no silent
  repair.

Workflow status: `completed`. Stage attempts and outputs auditable via
`workflow show` / `workflow attempts`.

## Known limitations observed

- `.prj` recognition covers WGS84 variants and OSGB36 only; other CRSs pass
  through as WKT and are quarantined by the geometry boundary (honest,
  not guessed). EPSG:27700 data would need pyproj for transformation —
  documented boundary limitation, not a defect.
- `axis_order` is `lon_lat` only for EPSG:4326, `unknown` otherwise.
- Egypt rejection means NE admin-0 is not fully canonical until the source
  geometry is repaired upstream or a repair proposal type exists.
