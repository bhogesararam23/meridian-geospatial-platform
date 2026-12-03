# GEO-0007 Handoff — M5 Gazetteer/Search/Geocoding

**Status:** implemented on `main` (dev-grade), real-data pilot verified.
**HEAD at handoff:** `feb7581` (see `git log` — commits `9025af2` →
`feb7581` are the GEO-0007 series).
**Working tree:** clean. All work committed; no stashes.

## What exists now

- `meridian/search/` — normalize, documents, retrieve, rank, geocode,
  index (lifecycle), service, jobs (workflow stages), server (FastAPI).
- `db/migrations/0009_search.sql` — generation-pinned
  search_documents / search_names / search_name_prefixes /
  search_document_sources + single-active-generation invariant.
- `meridian/extract/geonames.py` + csv-adapter zip/delimiter/skip_zero
  hardening; `mappings/geonames.mapping.json`, `gnis.mapping.json`.
- `benchmarks/pilot_geonames_m5.py` (ingest driver),
  `benchmarks/eval_search.py` (golden eval),
  `benchmarks/RESULTS_M5.md` (numbers + defect list).
- `decisions/adr/ADR-0012-search-backend-postgres-native.md`.
- `tasks/active/GEO-0007/{TASK,WORKLOG,REVIEWS}.md`.
- Renderer search UI in `renderer/`.

## Verified state (real PostGIS @127.0.0.1:55432)

- 51,396 active entities; release `rel-m5-pilot-01` (v2, geojson).
- Active search generation `01a239ca-9219-77b5-b114-bb3abc50f01e`,
  51,397 docs. Earlier demo generation retired.
- `pytest tests/` → 365 passed, 5 skipped (~4.5 min).
- `python benchmarks/eval_search.py` → 17/17 hit@1, MRR 1.000.

## How to reproduce

```
# env: MERIDIAN_PG_USER=meridian MERIDIAN_PG_PASSWORD=dev-local-only
#      MERIDIAN_PG_DB=meridian MERIDIAN_PG_HOST=127.0.0.1 MERIDIAN_PG_PORT=55432
python benchmarks/pilot_geonames_m5.py   # re-ingest (idempotent keys)
# build release via ReleaseService.build({}) then:
#   engine.submit("search_index", {"release_key": "..."}, ...)
#   Worker(engine).run_loop()
python benchmarks/eval_search.py
uvicorn meridian.search.server:app --port 8790   # /v1 API
```

## Known limitations / next steps

- Pilot slices are bounded (~2.5–3.5k records/country); full-dump
  ingest + alternateNamesV2 merge are the obvious scale-ups.
- G-NaF (licence review) and Overture (needs partitioned adapter)
  deferred — see WORKLOG dispositions.
- No street-address corpus coverage; structured address path is
  unit-tested only.
- Assertion→name licence projection is approximate (known limitation).
- Index build ~75 min single-worker; parallelize `_entity_rows`
  chunks for production scale.
- M4 defect closure (todo N: tile cap, polar seam, dynamic parity,
  Unicode labels) was NOT part of this task — still open.
- Direct commits to `main` were used per established session practice;
  AGENTS.md prefers task branches — flag if a PR-based flow is wanted.
