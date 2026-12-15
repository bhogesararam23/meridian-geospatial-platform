# Work log — GEO-0005

## 2026-12-02 — Baseline verified, task started

- `main` = `origin/main` = `49e90bc`, clean tree. GEO-0004 complete
  (206 tests, migrations 0001–0004, policy/1.1).
- Deps added for M3: pyshp==2.3.1 (shapefile), h3==4.2.1,
  s2sphere==0.2.5 (blocking benchmark); pyarrow 24.0.0 already present
  (GeoParquet). GeoPackage read via stdlib sqlite3 + GeoPackageBinary
  parsing — no geopandas/fiona dependency.
- ADR-0007 decision pending prototype evidence; Postgres-backed queue is
  the leading candidate (SKIP LOCKED, same durability domain as canonical
  store, zero new infrastructure).

## 2026-12-02 — Workstreams B–I implemented and committed

- B `f9b5ca1`: Postgres-backed durable workflow engine (ADR-0007 decision:
  Postgres queue over Temporal — same durability domain, zero new infra,
  batch stage-graph workload). SKIP LOCKED claims, leases+heartbeats,
  bounded retries w/ backoff+jitter, permanent/retryable classification,
  stage_attempts audit, CLI submit/list/show/attempts/retry/run.
  11 failure-injection DB tests.
- C `2660b50`: GPKG (stdlib sqlite3+GPB), GeoParquet (pyarrow), Shapefile
  (pyshp, zip traversal/size caps) adapters + versioned schema mapping;
  entity_create carries inline geometry+external_ids atomically.
- D `e508aa2`: MatchEngine — blocking, 5 signals, thresholds
  strong>=0.80/possible>=0.50, persisted candidate_matches with
  algorithm_version/threshold/decision/rationale; golden eval
  precision 0.70 recall 0.875, strong_false_positives 0.
- E `a000730`: H3 vs S2 vs grid blocking benchmark (2886 fixtures),
  ADR-0005 updated with evidence; no permanent partitioning migration.
- F `c277076`: QualityEngine — 6 deterministic rules -> quality_assessments
  (rule_id/result/severity/details); all 8 pipeline stages live;
  test_pipeline_e2e full lifecycle passes.
- G `1a2e54b`: ReleaseService — manifest (entities/assertions/geometry/
  provenance/source_records/versions/licence composition/artifact
  checksums), geojson+geoparquet+gpkg exports content-addressed,
  hard gates (licence/provenance/quarantine), activate/rollback via
  append-only release_activations; reproducible checksums verified.
- H `49781d1`: REAL pilot — natural-earth-10m-cultural (accepted, CC0,
  direct zip). Found+fixed real bug: downloader resolver=None crash on
  production network path (all prior tests injected resolvers).
  Workflow b314cbfb: 258 records -> 257 country entities+geometry,
  1550 quality assessments, Egypt rejected (genuine self-intersection).
  See pilot/RESULTS.md.
- I `3424ede`: meridian/ops.py summarize+explain_workflow, `meridian
  status`, `workflow explain`, stage telemetry in worker, all 5 adapters
  in extract CLI.
- Benchmarks `5c91e12`: bench_m3.py (3000 records: extraction 675/s,
  quality 104.5/s, proposals 616/s), RESULTS_M3.md, match_eval.json.
  Release verified on real data (rel-20261202-002, 3 formats, identical
  geojson sha across rebuilds). Fixed release engine r[11]->r[7] bug.
- `21b027e`: untracked generated release artifacts (bulk data not for git).
- Full suite: 254 tests OK (unittest discover, real PostGIS).

## 2026-12-02 — Adversarial reviews + remediation

- Three parallel review agents (workflow integrity, geo/identity,
  licensing/publication) reported findings; dispositions in REVIEWS.md.
- Review 1 fixes: dedicated heartbeat conn (was sharing activity conn),
  partial-write rollback, lease-lost abort, retry_state machine,
  stage_attempts retry_epoch (migration 0006), candidate_matches unique
  partial index + ON CONFLICT dedup.
- Review 2 fixes: match strong requires min signal mass (Springfield
  trap -> strong_false_positives 0); shapefile cp1252 fallback; closed
  axis_order vocabulary + matcher axis strictness; XYM swap quarantine;
  antimeridian edge-jump detection; release valid-time geometry pick;
  geoparquet/gpkg axis-order honesty (absent crs -> OGC:CRS84); name-block
  SQL normalization recall; quality CRS/axis consistency.
- Review 3 fixes: extract licence_domain bound to dataset card (was
  caller-controlled); content-addressed artifact names + activate/rollback
  re-hash verification; gates now check child licence domains, in-scope
  quality failures, per-entity source-record lineage; rollback restricted
  to retired releases + manifest gates; domain-evidence over-claim check;
  releases.version UNIQUE (migration 0007); geoparquet export writes real
  GeoParquet 1.0.0 geo metadata.
- Regression tests added: cp1252 DBF, tampered-artifact activation,
  never-activated rollback, domain over-claim, antimeridian edge jump.
