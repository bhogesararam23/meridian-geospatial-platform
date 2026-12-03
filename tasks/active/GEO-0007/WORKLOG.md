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

## 2026-12-03 — Search core implemented + verified (commit 9025af2)

- migration `0009_search.sql` applied: generations/documents/names/
  prefixes/document_sources; pg_trgm; single-active-generation index.
- `meridian/search/`: normalize (norm/fold/roman, stdlib-only),
  documents builder, index lifecycle, retrieve (exact/prefix/tsv/
  trgm/extid), rank (explainable signals), geocode (forward/
  structured/reverse/autocomplete), service, FastAPI server, jobs.
- `search_index` workflow registered in `pipeline.build_engine`.
- Verified live against NE release `rel-m4-ne-admin0-0001`:
  generation built 258 docs / validated / activated; forward
  ("France","japan","france"), reverse (Paris→France container),
  autocomplete ("fran"), structured all return correct results.
- extract stage gained `extra_files` resolution (archived blob →
  `{role}_path` adapter kwarg) for auxiliary inputs like
  alternateNamesV2.
- mapping.py gained `date` attribute type.
- Tests: 21 normalize + 13 geonames adapter + 15 DB + 14 API = 63
  passing (pytest, real PostGIS).

## 2026-12-03 — GeoNames adapter hardening + pilot launch

- BUG FIX: GeoNames zips ship `readme.txt` before the data member —
  adapter member selection now excludes readme and prefers the largest
  remaining .txt (was silently extracting the readme as data).
- `extract_geonames` streams members; `_open_member_path` added for
  on-disk archives so alternateNamesV2 (~1 GiB uncompressed) never
  buffers fully. `min_population` filter added (P-class only; admin/
  natural features keep empty population).
- csv adapter: `delimiter` + `skip_zero_coords` kwargs; zip member
  auto-open for GNIS-style archives.
- Cards updated: geonames download_urls now list per-country pilot
  zips + alternateNamesV2; usgs-gnis stale shapefile URL replaced with
  live DomesticNames per-state pipe-delimited zips.
- mappings/: `geonames.mapping.json` (entity_class=place; feature_type
  derived from feature_class/code), `gnis.mapping.json`.
- Pilot `benchmarks/pilot_geonames_m5.py` launched: 18 countries,
  bounded slices (~2500-3500 records each via max_records; MV done =
  149 records end-to-end: acquire→decide all green, 38.7s).
- GNIS Delaware ingest submitted (csv adapter, `|` delimiter,
  skip_zero_coords) — in flight.

## Source dispositions (Workstream C)

- **GeoNames**: integrated. CC-BY-4.0 verified; per-country zips +
  alternateNamesV2 declared; adapter streams, lang-tagged alt names
  via `alt_names_v2`.
- **USGS GNIS**: integrated (Delaware pilot). Card URL was stale
  (404); replaced with live DomesticNames_*_Text.zip URLs. Domestic
  Names is pipe-delimited inside zip — csv adapter handles via
  delimiter+skip_zero_coords. Full US ingest deferred (volume).
- **Geoscape G-NAF**: DISPOSITION — deferred. data.gov.au direct zip
  exists (~1.5 GiB PSV quarterly) but card licence is
  "accepted_with_restrictions": CC-BY-4.0 + mail-generation carve-out
  + conditional commercial use. Mail restriction irrelevant to
  gazetteer; commercial-use condition needs rights review before
  redistribution. PSV format would need delimiter adapter config
  (supported). Revisit after pilot.
- **Overture Maps places**: DISPOSITION — deferred. s3:// GeoParquet
  requires ranged/bbox-filtered reads; our adapters take whole-file
  bytes and releases are ~50GB+. Needs a streaming partition adapter
  first. Licences per-source (CDLA/Apache/CC0, no OSM) are compatible
  with the open domain.

## Pilot ingest complete (2026-12-03)

- 20/20 ingest_dataset workflows completed, 0 failed: 19 GeoNames
  country dumps (AM, BD, DE, EG, FR, GE, GR, ID, IL, IN, IR, JP, KR,
  KZ, MN, MV, NP, SA, TH, TW, UA, VN — bounded slices) + GNIS
  DomesticNames_DE (Delaware). One GNIS extract dead-lettered on a
  stale worker (pre-delimiter csv adapter); revived via retry_stage +
  fresh worker, completed.
- Canonical state: 51,396 entities (48,438 geonames records, 2,957
  GNIS records), all active, licence_domains=['open'].
- Release rel-m5-pilot-01 built (v2, geojson, 51,396 features,
  manifest_sha256 7282a71b…).
- search_index workflow submitted; first build dead-lettered at scale
  (geometry query param flattening — chunk+[today,today]); fixed in
  index.py, stage retried, build running (~700 docs/min, ETA ~1h).

## Real-corpus verification + eval (2026-12-03, final)

- Index generation 01a239ca-… activated: 51,397 docs. Build ~75 min.
- Real-corpus defects found & fixed (see RESULTS_M5.md):
  geometry-query param flattening; MAX_NEAREST 500m→100km;
  structured locality-as-query; country code alpha-2 resolution.
- Golden eval rewritten to corpus-verified targets (bounded slices —
  absent cities documented, not asserted): 17/17 hit@1, MRR 1.000.
- Reverse/structured/autocomplete spot-checked on real data — all
  return correct, honestly-precised results.
- Full suite: 365 passed, 5 skipped (real PostGIS). Benchmarks in
  benchmarks/RESULTS_M5.md.
- Commits this session: 1248333 (reviews+eval harness), 4e8c0df
  (param flattening), 7feee7b (worklog), 6d45ce9 (corpus fixes+eval).
