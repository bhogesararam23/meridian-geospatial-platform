# GEO-0011 — Worklog

Ledger of commits and verification evidence. Format: SHA — scope —
validation — push status.

## 2025-12-04 (continued thread)

- `9cac36d` fix(GEO-0011): merge all zoom partitions in PMTiles assembly
  — `tile_assemble` overwrote `tiles` per partition so only the last
  zoom survived. Streaming k-way merge + dup/conflict detection +
  actual-zoom metadata. Validated: `tests/test_tile_assemble.py` 7/7.
- `bf73465` feat(GEO-0011): optional `tileset_key` base override for
  rebuilds — needed because single-matrix `register_tileset` doesn't
  return keys; deterministic `{release_key}-{matrix}` fallback added
  to `tile_activate`. Validated: `test_tile_jobs_db.py` additions.
- `198d4b2` feat(GEO-0011): pilot archive rebuilt multi-zoom; deploy DB
  port + E2E — `tile_build` workflow produced
  `rel-m5-pilot-01-v2-webmerc` (1235 tiles z0–8, sha 74bdbc1a…;
  previous active had 776 tiles z0–3 sparse). Old row retired.
  Verified: PMTiles reader zoom histogram, tile server 200s,
  gateway `/v1/tiles/.../tilejson` + tile fetch, Playwright world-view
  render, `node e2e/run.mjs` world-zoom vector assertion.
  compose: postgis → `127.0.0.1:55432` for operator CLI.
- `57d8ef4` fix(GEO-0011): isolate deploy compose project; Postgres
  port 55433 — `name: meridian-deploy` prevents container/network/
  volume collision with dev project (previously deploy `up` replaced
  dev postgis and shared `pgdata`). Verified clean install on fresh
  volumes: migrate exit 0, all services healthy, `apikey create`,
  `/v1/system/capabilities` + `/v1/data/datasets` 200 via :8080.
  NOTE: first `up` had migrate race postgis init (exit 1, connection
  refused); second `up` succeeded — depends_on already
  `service_healthy`; likely postgis healthcheck passed during initdb.
  Watch item: may need migrate retry or postgis init completeness.

## Verification commands (actual)

- `python -m pytest tests/test_tile_assemble.py` — 7 passed
- `python -m pytest tests/test_tile_jobs_db.py` — 10 passed (container,
  `meridian_test` DB)
- PMTiles zoom histogram of `rel-m5-pilot-01-v2-webmerc` — entries at
  z0–z8 (1235 tiles)
- `node e2e/run.mjs` against local stack — 17/17 incl. world-zoom
- `docker compose -f docker-compose.deploy.yml --env-file .env.deploy
  up -d` — all healthy; gateway 401 without key; 200 with key

## 2025-12-04 (cont.)

- `45c4ce6` docs(GEO-0011): task packet + worklog — reconstructed M9
  scope (no milestone brief in-repo; workstreams self-derived).
- `ac69686` fix(GEO-0011): bound raster renders; 120s gateway timeout
  for tiles — root cause of deploy-stack raster 503s: unbounded
  CPU-heavy COG renders in FastAPI threadpool blew the 30s proxy read
  timeout under cold-cache bursts. `MERIDIAN_RASTER_MAX_RENDERS`
  semaphore (default 4) + raster tile paths now use BIG_READ.
  Tests: 36/36 on meridian_test.
- `56b5f40` test(GEO-0011): waitDecodeIdle before search UI checks —
  SwiftShader decode of z0-8 archive starved DOM updates; E2E 18/18.
- `3414cb9` feat(GEO-0011): /v1/data/coverage + tile-build bounds —
  tile-build bounds — catalogue.coverage() per-family summary;
  tile_assemble accumulates per-zoom tile-footprint unions and
  register_tileset persists manifest.bounds (finest-zoom union);
  pilot archive backfilled (z8 union: W-81.56 S5.62 E140.63 N54.98).
  Live-verified via gateway with data:read key; scope denial verified
  with map-only key (403). 27 tests pass.

## Known issues

- Deploy-stack E2E (E2E_APP/E2E_API pointed at :8080/:8080) showed
  raster tile 503s/timeouts and DEM decode=0 during burst; a manual
  30-concurrent curl showed 4×200/26×404 (edge tiles legitimately
  404), no 503 — suggests cold-cache stampede or transient CPU
  contention, NOT yet root-caused. Workstream F.
- `docker-compose.deploy.yml` migrate raced postgis on first boot of
  a fresh volume (see above).
- e2e/artifacts*.png show local modifications (screenshots) — not
  committed.

## 2025-12-04 (mandate received)

- `c272fdd` docs: BASELINE_AUDIT.md + TASK.md rewritten for full M9
  mandate (packages M9-A..O; all inherited items classified).
- `3a2e1ae` fix: migrate connect-retry (MERIDIAN_MIGRATE_WAIT_S=60s)
  + pg_advisory_lock — closes §5.2 fresh-volume race.
- `4f6a47b` test: PMTiles edge cases — bad version, short header,
  entry overrun, checksum mismatch, z0+z5+z12 merge, z/x/y readback.
  12/12 pass.
- `1dcd128` docs: DECISIONS.md (D1–D5) + BLOCKERS.md gap register.

### Verification this session
- pytest test_tile_assemble.py: 12/12
- pytest test_e2e_db.py -k migrat: 1/1; `db migrate` idempotent
- Prior: 36/36 gateway+raster, E2E 18/18, deploy clean-install

## 2025-12-04 (session 2)

- `fbe022e` feat: raster_terrain pipeline — hillshade/slope/aspect
  derivatives from DEM COG (Chebyshev-1 nodata dilation fix);
  verified live end-to-end (slope tileset z8-14, tiles render 200).
- `2278677` feat: source freshness (M9-J core) — migration 0014
  `source_checks`, `meridian/freshness.py` (HEAD/GET-range probes via
  pick_download_url; current/changed/unavailable/not_monitorable;
  report adds stale-vs-cadence + unknown), CLI
  `freshness check|report`, `GET /v1/data/freshness`.
  8/8 DB tests pass; live check vs download.geonames.org = 200.

### Verification this session
- pytest tests/test_freshness.py: 8/8 (meridian_test)
- Migration 0014 applied to dev `meridian` + `meridian_test`
  (last_modified stored as text — HTTP-date is opaque); both DBs
  carry final-file checksum d30ceb58
- `freshness check --dataset geonames` live: status=current,
  http_status=200
- `freshness report` live: 1 current / 2 unknown

### Known limitation (freshness)
- GeoNames/GNIS records point at directory/API landing URLs, not
  versioned files → fingerprint headers all null → can only report
  current/unavailable, never changed. Real change detection needs
  per-file download_urls (e.g. geonames allCountries.zip) — registry
  data fix, not code. M9-J remaining: scheduled runs, change→
  re-ingest trigger, per-dataset file URLs.
- `946d56a` feat: `.mrregion` packages (M9-K) — meridian/region/
  package.py + CLI `region build|verify`; ZIP w/ manifest.json
  (schema 1.0) + vector PMTiles + raster source COGs, bounds
  intersection filter, sha256 self-check. Live-built
  data/artifacts/ch-pilot-v1.mrregion (vector z0-8 + DEM/S2/slope
  COGs), verify ok. 5/5 DB tests.

### Verification this session (cont.)
- pytest tests/test_region_pkg.py: 5/5 (meridian_test)
- `region build` + `region verify` on dev DB: ok=true, 4 entries

### Known limitation (.mrregion)
- Ships whole active artifacts intersecting bounds — no tile/COG
  subsetting; remote (s3://) locators read fully into memory (§8.4
  caveat). Region registry/release-of-regions not modeled.
- `872e7a2` feat: coverage grid + gaps (M9-D) — catalogue.
  coverage_grid/coverage_gaps (slippy-tile cell math, per-family
  bounds union, cap 500k cells/zoom≤10) + GET /v1/data/coverage/
  grid|gaps. Live: vector 33 cells, raster 1, routing 1 @z4.
  7/7 DB tests.

### Verification this session (cont.)
- pytest tests/test_coverage_grid.py: 7/7 (meridian_test)
- live coverage_grid z4 + gaps query on dev DB: sane output

### Known limitation (coverage)
- Grid computed per-request from bounds (not a persisted cell
  index); cell = intersects-bounds (conservative). Explorer UI and
  per-dataset gap attribution still open (M9-D remainder).
- `232d408` feat: curated OpenAPI (M9-L) — per-method proxy routes
  (unique operationIds, warnings gone), scripts/export_openapi.py →
  docs/api/openapi.json snapshot, drift test, docs/api/OPENAPI.md.
  openapi 4/4 + gateway 20/20 pass.

### Verification this session (cont.)
- pytest tests/test_openapi.py: 4/4; tests/test_gateway.py: 20/20
- app.openapi(): 25 paths, 29 ops, all operationIds unique

---

# Session 3 — continuation run (2026-12-04, branch `task/GEO-0011-global-expansion`)

Starting point: `15a4841` (remote head, verified equal to `origin/…`);
`main` = `539518b`. Local branch was missing, created as a **tracking** branch
of the existing remote branch (no replacement branch, no force-push, no reset;
working tree was clean). Authorship: commits are authored as the repository
owner with Claude as `Co-Authored-By`, per instruction. Work stayed on the
task branch (the later "push to main" line was not repeated in the final
instruction and conflicts with "PR against main, do not merge"; nothing was
pushed to `main`).

## Part 1 — Diagnosis of "the current error"

**Instruction:** find the unresolved error in the remote Claude Code
execution/logs; identify, reproduce, root-cause, fix, test, record.

**What I could actually inspect and what it showed (observed facts):**

1. `list_sessions`: the only GEO-0011 session is this one; no earlier session
   transcript or log for this task exists in the account, so there was no
   remote actor output to read.
2. GitHub Actions on `15a4841`: registry-quality, documentation-quality and
   canonical-quality **success**. `provider-quality` and `renderer-quality`
   had **never run** on any GEO-0011 commit.
3. Local reproduction in a fresh container: no Docker daemon, no PostgreSQL
   with PostGIS (`failed to connect to the docker API`; `db migrate` →
   `MERIDIAN_PG_PASSWORD is not set`; without a DB 202 tests are skipped).
   With PostGIS 3.4 installed (operator-approved) and a scratch cluster:
   pytest **506 passed / 5 skipped**; CI-style `python -m unittest discover`
   **511 OK (skipped=5)**. No failing command, traceback or failing test was
   reproducible at the start.

**Conclusion (not overstated):** I did **not** find a single failing command
that matches "an unresolved error in the remote execution". The concrete,
reproducible defects found while diagnosing are listed below, each fixed at its
root cause with a regression test. If the original error was something I
cannot see (e.g. a transient runner failure or a log outside this account), it
remains unidentified.

| # | exact failure | root cause | fix | verification |
|---|---|---|---|---|
| 1 | CI never ran gateway/SDK/deploy/renderer checks on task branches | `provider-quality`/`renderer-quality` triggered only on `push: main` and PRs | `075a860` add `task/**` | `provider-quality` ran green on `4fafedd`, `048dc54` |
| 2 | `python -m meridian <cmd>` hung forever (3 processes blocked > 700 s in `pg_advisory_lock`) | `migrate()` took a *session-level* advisory lock "released on connection close"; a worker daemon keeps its connection open → never released (introduced by `3a2e1ae`) | `acd445a` transaction-scoped lock, table creation inside it, `migrate()` ends its own transaction | 2 regression tests failed on old code (`LockNotAvailable`), pass now; `pg_locks` shows 0 held |
| 3 | `/v1/data/coverage/grid?zoom=99` → opaque 500 | `HTTPException` never imported in `gateway/server.py` (since `872e7a2`) | `d16a03d` | new HTTP tests (400s) incl. grid/gaps |
| 4 | `ProgramLimitExceeded: total size of jsonb object elements exceeds 268435455 bytes` building a 114,631-entity release | whole manifest stored in one jsonb row | `621a73c` compact DB manifest + artifact ref | real release built in 43 s; 4 tests |
| 5 | regional workflows blocked each other (`pg_blocking_pids`) | all regions shared one adapter identity → scope = every region | `0944005` region-specific adapter id | regression test (disjoint scopes) |
| 6 | match stage: 3 workers minutes in one query | unindexed regexp name-blocking scan, O(records × assertions): 20.3 ms/lookup | `53bc628` bounded-prefix expression index | EXPLAIN 0.26 ms (79×); oracle test |
| 7 | (found by review) freshness probe fetched private/metadata addresses and followed redirects blindly | no SSRF controls | `e6a939f` | 4 of 5 tests failed before |

Environmental cause recorded: this container lacks Docker and PostGIS; the
compose deploy path was **NOT RUN** this session.

## Part 2 — Stages executed

Stage A (stabilisation): migrate race fixed properly (#2); bounded-memory
archive publication (`3aca27f`); coverage endpoint errors fixed (#3).
**NOT re-run:** deploy clean-install (no Docker), raster concurrency stress,
browser E2E.
Stage B: full resumable GeoNames + alt names (`d630c4d`), regional pilots
(`2b12d72`, `0944005`, `c37ef89`), 7 regions / 114,631 governed entities.
Stage C: regional search generations (`048dc54`), measured coverage
(`a0df087`), multilingual golden set + evaluator (`b648dc3`), ranking and
autocomplete fixes (`5e55c9a`, `6c2da32`), retrieval/reverse cost
(`f5338ce`, `21ce0ca`).
Stage D: snapshot-anchored freshness + `refresh_snapshot` (`1e5f2f6`), SDK
(`afb7282`).
Stage E: workflow cancel (`0e8e8f8`), SSRF (`e6a939f`), load benchmark
(`a57934f`), backup drill (`64e39fa`), reviews G1–G3 (REVIEWS.md).

## Commit ledger (this session; all pushed to the branch)

| SHA | scope | validation |
|---|---|---|
| `075a860` | CI: task/** push trigger | workflow YAML; later runs green |
| `59966eb` | GeoNames card: declare allCountries.zip | `registry_check` 0 errors |
| `d630c4d` | bulk staging + migration 0015 | 12 tests; real 13.48 M rows, kill-9 resume |
| `2b12d72` | promote_region + migration 0016 | 7 tests |
| `3aca27f` | `put_file` bounded publish | 6 tests (peak < 6 MiB @ 48 MiB) |
| `0e8e8f8` | `Engine.cancel` | 6 tests; used for real on 6 workflows |
| `53bc628` | name-blocking index (migration 0017) | 16 match tests; EXPLAIN 20.3→0.26 ms |
| `0944005` | region-specific adapter id | regression test |
| `048dc54` | regional search generations (0018) | 11 tests; 62 existing unchanged |
| `d16a03d` | HTTPException import | HTTP tests |
| `a0df087` | coverage index (0019) + API/CLI | 7+1 tests; real 5.78 M features, 18.2 s |
| `4fafedd` | process-pool workers | measured GIL cause |
| `acd445a` | migrate lock leak | 3 tests (2 failed before) |
| `621a73c` | compact release manifest | 4 tests; real release 43 s |
| `5e55c9a` | ranking 1.1 prior | 5 tests; golden 66.8→76.7 % hit@1 |
| `6c2da32` | autocomplete candidates | 4 tests (3 failed before); prefix hit@10 69→97.6 % |
| `b648dc3` | golden set + evaluator | 331 queries, reproducible byte-for-byte |
| `1e5f2f6` | snapshot freshness + refresh_snapshot (0020) | 22 tests; live upstream = current |
| `afb7282` | TS SDK | 17/17, tsc clean |
| `c37ef89` | review G1 fixes | 3 of 4 tests failed before |
| `fa5e995` | review G2: AmbiguousGeneration | test failed before |
| `e6a939f` | review G2: freshness SSRF | 4 of 5 failed before |
| `f5338ce` | retrieval cost bounds | quality identical; p95 648→401 ms |
| `21ce0ca` | reverse prefilter | geometry + antimeridian tests; 8.3→47.8 req/s |
| `a57934f` | load benchmark | `benchmarks/results/load_m9.json` |
| `64e39fa` | backup drill | 15/15 fingerprints, dump 56.6 s / restore 195 s |

Documentation commits (TASK/WORKLOG/HANDOFF/RESULTS/REVIEWS/DECISIONS/
BLOCKERS/STATUS/ROADMAP) follow this ledger in git history.

## Verification commands (actual results)

```
python -m pytest tests -q            # 633 passed, 5 skipped, 40 subtests (S3 endpoint)
python -m unittest discover -s tests # run at session start: OK (skipped=5), 511 tests
cd sdks/typescript && npm test       # 17 pass
python scripts/check_docs.py         # 0 errors, 12 pre-existing warnings
python scripts/registry_check.py     # 0 errors, 0 warnings
python -m meridian ingest reconcile …# ok: true
python scripts/backup_drill.py …     # ok: true (15/15 fingerprints)
```
Unresolved test flake: 1 of 11 full-suite runs showed one failure whose name
was not captured; 7 later runs (2 under CPU saturation) passed. See
"Final code-head verification" below for the last run, captured whole.

## Findings that changed the plan during the run

* Measured throughput of the governed canonical path (~120 rows/s) ruled out
  promoting all 13.5 M features; promotion is region-bounded (D7).
* Orphan derived rows (100,010) from the cancelled first regional attempt cannot
  be deleted (immutability trigger) — documented, inert.
* The pilot entities were promoted **before** the review-G1 fixes, so their
  derived records lack the `alt_snapshot` attribute (recoverable from workflow
  input). Not re-promoted.
* The first load run's Postgres CPU/RSS accounting was wrong and was replaced;
  the first run is kept as a labelled baseline.

## State NOT reached (explicitly)

Routing regions/adapters/alternatives (M9-H), spatially subsetted `.mrregion`
and a region registry (M9-K), EO indices and regional raster pilots (M9-I),
renderer label/visual-regression (M9-F), new lawful dataset admissions
(M9-B), coverage explorer UI, spatial tile partitioning (z0–7 build ≈ 37 min),
metrics endpoint/TLS profile, scheduled freshness runs, independent (non-self)
adversarial review. **M9 is NOT complete and no PR was opened.**

## Final code-head verification (code checkpoint `64e39fa`, docs after it)

Run locally against real PostGIS 16 / PostGIS 3.4 (scratch cluster), output
captured in full, no filtering:

```
python -m pytest tests -q               -> 633 passed, 5 skipped, 4 warnings, 40 subtests passed in 57.98 s
python -m unittest discover -s tests    -> Ran 638 tests in 54.4 s — OK (skipped=5)   (what CI executes)
python scripts/registry_check.py        -> 0 error(s), 0 warning(s)
python scripts/check_docs.py            -> 0 error(s), 12 warning(s) (pre-existing TBD markers)
cd sdks/typescript && npm test          -> pass 17, fail 0
```
The 5 skips are S3/MinIO tests (`MERIDIAN_S3_ENDPOINT` unset) — **NOT RUN**.

### CI evidence (GitHub Actions, branch `task/GEO-0011-global-expansion`)

* `canonical-quality` (PostGIS service, Python 3.12, `unittest discover`,
  migrations 0001–0020 on a fresh DB) — **success on every pushed head checked,
  including `9435155`** (`075a860`, `d630c4d`, `048dc54`, `4fafedd`, `acd445a`,
  `621a73c`, `b648dc3`, `1e5f2f6`, `afb7282`, `e6a939f`, `21ce0ca`, `a57934f`,
  `64e39fa`, `9435155`).
* `registry-quality`, `documentation-quality` — success on `9435155`.
* `provider-quality` (gateway/SDK/deploy checks; path-filtered) — success on
  every head where it triggers: `075a860`, `d630c4d`, `2b12d72`, `0944005`,
  `048dc54`, `4fafedd`, `1e5f2f6`, `afb7282` (the last commit touching its
  paths). It had never run on this branch before `075a860`.
* `renderer-quality` — not triggered (no `renderer/**` change).
* Not covered by CI: S3/MinIO tests, browser E2E, Docker deploy bring-up beyond
  what `provider-quality` itself does.

## Session 4 — remaining packages (branch `task/GEO-0011-m9-remaining`)

| commit | what | verification |
|---|---|---|
| `8527f42` | M9-K: region registry (migration 0021), spatial subset `.mrregion` 2.0, deep verify, gateway `/v1/regions*`, CLI, TS SDK | 689 pass at that head; real CH/JP/NZ packages built/activated |
| `c90f7c4` | M9-E: per-thread pyproj Transformer cache (tile prep 26×); content-identity region staleness | 694 passed, 5 skipped; part sha256 identical on real release |
| `840ea06` | M9-B: per-unit admission (migration 0022), geoBoundaries blanket claim withdrawn; live survey 198 units → 100 admitted / 98 quarantined | 17 new tests; CHE/JPN/CAN refused, NZL-ADM1 acquired (live) |
| `4634ae3` | M9-B: pipeline `unit_key` gate; NZL-ADM1 → 17 governed entities on the pilot DB | 712 passed, 5 skipped; pilot DB: 17 source_records, 0 for quarantined units |

Corrections recorded honestly: (1) the first rebuild timing "18 s" replayed
completed partitions via idempotency keys and is not a measurement; the real
figures are in RESULTS_M9 §6. (2) The commit body of `840ea06` lost the word
"admitted" in one sentence (unquoted shell heredoc swallowed backticks);
published, not rewritten. (3) M9-B survey used the metadata API only; the
licence of each unit's *upstream* source was not independently re-verified.
| `dd9a012` | M9-H: penalty-method route alternatives; TIGER 3-county Delaware region eval | 724 passed, 5 skipped; 60-pair independent validator clean |
| `7f07d27` | M9-I: NDVI/NDWI + `raster_index` workflow; raster stage-chaining and integer-COG fixes; real S2C scene published | 743 passed, 5 skipped; declared-offset run failed closed, override run completed; tiles rendered |
| `7bf9002` | test flake root-caused: `ApiKeyDBTests.test_create_verify_list_revoke` built its "wrong key" by replacing the last character with `"x"`; keys are `token_urlsafe(30)` so the last char is uniform over 64 symbols and 1 run in 64 the "wrong" key IS the key (CI `canonical-quality` on 503d262 caught it: "AuthError not raised"). Test now always changes the character. | gateway tests 21 passed |
| `2ad14bf` | M9-L: Python SDK (stdlib-only) + parity/OpenAPI-coverage tests; `/v1/data/raster` added to both SDKs | 44 Python SDK tests (incl. real gateway), TS 18/18 |
| `74bf9bc` | M9-N: gateway `/metrics` (Prometheus), bounded histograms; HELP-injection and empty-output defects caught by a strict exposition parser | 797 passed, 5 skipped |
| `1ddcaa1`, `f71881b` | M9-F: label placement module + text-priority, cache-key + tofu-disclosure fixes, tile `population` (1.1), browser visual harness (22 checks, mutation-tested) | 799 passed / 5 skipped (py), renderer 52 pass, visual 22/22 |
| `b2faa4d` | CI fix: `renderer-quality` failed on `f71881b` because `node --test` discovered the Playwright harness under `test/` ("Cannot find module 'playwright'"). Harness moved to `renderer/visual/`, playwright 1.63.0 pinned (lockfile), 4 KB fixture tracked, new `renderer-visual` job (fonts + Chromium). Nothing skipped. | renderer unit 52 pass / 2 pre-existing skips; visual 22/22; CI `renderer-quality` success on `b2faa4d` |
| (review fixes) | PR #3 code review, important findings fixed: an admission is now bound to its own unit's URL (pipeline) and re-checked against the publisher's CURRENT record at acquire time (CLI); NC/ND licences quarantined whatever the word order; alternatives computed only after the primary route succeeds; SDK read timeouts mapped; CLI input validated. Second flake root-caused: `test_cache_is_per_thread` compared `id()` of freed objects (reused ids; CI `canonical-quality` on `b2faa4d`: `2 != 3`) — now keeps the objects alive. | 804 passed / 5 skipped (pytest), 809 tests OK (`unittest discover`), TS SDK 18/18, registry 0 errors, docs 0 errors, compose config valid |

Not run this session: Docker image build / deploy stack (no Docker daemon; CI's
`deployment-config` job runs the build), S3/MinIO tests (5 skips), browser E2E
(`e2e/run.mjs`, needs the full service stack).
| `95be9a2` | PR #3 squash-merged into `main` (15 commits; tree identical to head `e1cf0f3`; PR checks 9/9 success incl. `renderer-visual`, `deployment-config`). M9 remains in progress — partial checkpoint. | merge SHA verified on `origin/main` |

## Session 5 — continuation on `main` (2026-12-06)

Started at `a6325dd` (`origin/main`, clean). No PostGIS (`MERIDIAN_PG_PASSWORD`
unset) and no Docker daemon.

| commit | what | verification |
|---|---|---|
| `6517874` | M9-E: Web Mercator z3 NDJSON bins (ADR-0016); k-way assembly of spatial parts; centroid fallback removed (`BUILD_VERSION` 1.2) | `tests/test_tile_spatial.py`, `test_tile_geom.py`, `test_tile_assemble.py` passed. Synthetic `tracemalloc`: 20,000 features, 3,533,385 bytes, DOM peak 22,296,587 vs stream peak 199,336. Pilot rebuild **NOT RUN**. `tests/test_tile_jobs_db.py` **NOT RUN** (no PostGIS). |
| `cc5d340` | M9-G/N: alpha-2 generation pruning, federation cap 4, partial regional failure, 2s API-key cache, 256-series metric cap | `tests/test_search_federation.py`, `test_auth_cache.py`, `test_metrics.py` passed. `benchmarks/load_m9.py` **NOT RUN** (no PostGIS). |

`python -m pytest tests -q` at this working tree, before the docs commit:
430 passed, 394 skipped, 2 failed. Failures reproduced in isolation and are
not in the diff: `tests/test_storage_stream.py` builds `\\C:\...` from a
`file:///` locator (Windows), and `tests/test_region_subset.py` cannot
unlink a rasterio TIFF (Windows file lock). Both pre-exist this session.

Not run: Docker deploy, S3/MinIO, browser E2E, renderer suite (renderer
sources were not changed), pilot tile rebuild, search load benchmark,
independent review.

## Session 6 — local M5 pilot on the dev PostGIS volume (2026-12-06)

Docker Desktop engine 29.8.0 started. The dev volume was started, not recreated. Migrations 0015–0022 applied. Entity count remained 51,246. The 114,631-entity release is not in this database.

ADR-0016 rebuild: see RESULTS_M9 §17. Active tileset is now `rel-m5-pilot-01-adr0016-webmerc` (459 tiles, z0–7). `rel-m5-pilot-01-v2-webmerc` is retired and its file remains. Search coverage cells built at zoom 6. HTTP load benchmark NOT RUN. No new dataset promoted. pytest NOT RUN against this database (it truncates).
