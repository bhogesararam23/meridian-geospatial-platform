# GEO-0005 Handoff — M3 Autonomous Data Operations

**Status:** COMPLETE — all §17 acceptance criteria satisfied or honestly
dispositioned.
**Branch:** `main` (direct-to-main policy)
**Remote SHA verified:** `eeb43f9` = `origin/main` at handoff write time
(this handoff + TASK.md status commit follow immediately after).
**Start SHA:** `49e90bc` (verified = origin/main at task start).
**Working tree:** clean.

## What was built

- **Workflow engine** (`meridian/workflow/`): Postgres-backed durable
  orchestrator — SKIP LOCKED claims, leases + dedicated heartbeat
  connections, bounded retries w/ backoff+jitter, permanent/retryable
  classification, `stage_attempts` audit with retry_epoch, CLI
  submit/list/show/attempts/retry/run/explain. ADR-0007 decided: Postgres
  queue over Temporal.
- **Extraction** (`meridian/extract/`): GeoPackage (stdlib sqlite3 + GPB),
  GeoParquet (pyarrow, geo metadata 0.4.0/1.0.0/1.1.0), Shapefile (pyshp,
  zip safety caps, cp1252 fallback, .prj WKT→CRS) + versioned schema
  mapping (`mapping.py`).
- **Entity resolution** (`meridian/match/`): 5-signal deterministic
  matcher, spatial blocking via PostGIS, persisted append-only
  `candidate_matches`, golden eval harness. No auto-merges.
- **Quality** (`meridian/quality/`): 6 deterministic rules →
  `quality_assessments` with deterministic IDs + dedup.
- **Releases** (`meridian/release/`): manifests (scope, canonical state,
  provenance, source records, versions, licence composition, artifact
  checksums), geojson/geoparquet(1.0.0 geo metadata)/gpkg exports,
  content-addressed artifacts, hard gates, policy-controlled
  activate/rollback with artifact re-hash verification.
- **Pipeline** (`meridian/pipeline/stages.py`): 8-stage ingest workflow
  (acquire→extract→map→match→quality→propose→verify→decide) with
  licence binding to dataset cards.
- **Ops** (`meridian/ops.py`): status/health/summary, `workflow explain`.
- **Migrations:** 0005 (workflow+releases), 0006 (review remediation:
  retry_epoch, match dedup index), 0007 (releases.version UNIQUE).

## Evidence

- **Tests:** 259 passing on real PostGIS (`docker compose`,
  127.0.0.1:55432): `MERIDIAN_PG_PASSWORD=dev-local-only MERIDIAN_PG_PORT=55432 python -m pytest tests -q`
- **CI:** `.github/workflows/canonical-quality.yml` — PostGIS service +
  full `unittest discover`; covers all new tests automatically.
- **Benchmarks:** `benchmarks/RESULTS_M3.md` + raw JSON in
  `benchmarks/results/` (extraction 675 rec/s, quality 104.5 rec/s,
  proposals 616/s @ 3000-record scale; match eval precision 0.70 /
  recall 0.875 / strong_false_positives 0; H3-vs-S2 blocking study →
  ADR-0005).
- **Real-source pilot:** Natural Earth 10m admin-0 (accepted, CC0) —
  workflow `b314cbfb`, 258 records → 257 country entities + geometry,
  1 correct quarantine (Egypt self-intersection). `pilot/RESULTS.md`.
- **Adversarial reviews:** 3 independent reviews; all findings fixed or
  dispositioned — `REVIEWS.md`.

## Key commits (main, all pushed)

`f9b5ca1` workflow · `2660b50` adapters+mapping · `e508aa2` matcher+eval ·
`a000730` blocking bench/ADR-0005 · `c277076` quality+stages · `1a2e54b`
releases · `49781d1` NE pilot · `3424ede` ops/CLI · `5c91e12` benchmarks ·
`21b027e` artifact gitignore · `4bfef09` review remediation · `eeb43f9`
docs.

## Known limitations (honest)

- Single-node dev Postgres; no distributed worker fleet, no PITR.
- Release artifact `locator` = local filesystem paths; checksums are the
  integrity anchor. Object-storage locators are a later milestone.
- Antimeridian-crossing and polar geometries stored verbatim with
  warnings; `cut_antimeridian` exists but is not auto-applied in ingest.
- `releases.version`/`release_key` allocation is read-then-insert;
  UNIQUE constraints make races fail loudly (acceptable single-operator).
- Match precision 0.70 on the small golden set — conservative by design;
  misses surface as `no_match`, never merges. Thresholds not tuned for
  looks.
- Shapefile adapter buffers records in memory per layer (pyshp
  iterShapeRecords materialized for cp1252 retry) — fine at pilot scale.
- Bench numbers are single-machine dev-DB; no planet-scale claims.
- OSM legal review (L1–L12) still outstanding from GEO-0004 — OSM-domain
  isolation is enforced in code but publication of OSM-derived releases
  awaits that review.

## Next technically justified milestone

M4 candidates: (a) second real-source onboarding across a different
geometry/format mix to harden the pipeline; (b) object-storage artifact
store + distributed workers; (c) renderer/tile engine consuming pinned
releases (first public product surface); (d) OSM legal review completion
to unlock the largest open dataset class.
